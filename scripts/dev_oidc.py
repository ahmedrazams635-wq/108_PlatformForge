#!/usr/bin/env python3
"""DEVELOPMENT ONLY identity provider, for running the platform without Keycloak.

It signs real RS256 tokens (the API verifies them exactly as it would Keycloak's) but
has NO passwords: anyone who can reach it can pick any demo user. It therefore only
listens on 127.0.0.1. The signing key is generated at start-up and never saved.
"""

import argparse
import html
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

USERS = {
    "dana": (["developer"], ["payments"]),
    "lee": (["team-lead"], ["payments"]),
    "ada": (["platform-admin"], []),
    "alan": (["platform-admin"], []),
}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CODES: dict[str, tuple[str, str | None]] = {}  # code -> (user, nonce)
REFRESH: dict[str, str] = {}
ISSUER = ""


def sign(user: str, audience: str, nonce: str | None = None) -> str:
    roles, teams = USERS[user]
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "sub": f"dev-{user}",
        "aud": audience,
        "iat": now,
        "exp": now + 3600,
        "preferred_username": user,
        "name": user,
        "email": f"{user}@example.invalid",
        "email_verified": True,
        "realm_access": {"roles": roles},
        "groups": [f"/{t}" for t in teams],
    }
    if nonce:
        claims["nonce"] = nonce
    return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": "dev"})


def token_response(user: str, nonce: str | None) -> dict:
    refresh = secrets.token_urlsafe(24)
    REFRESH[refresh] = user
    return {
        "access_token": sign(user, "platformforge-api"),
        "id_token": sign(user, "platformforge-portal", nonce),
        "refresh_token": refresh,
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": "openid profile email",
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body: bytes, kind: str = "application/json", **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, status: int = 200):
        self.reply(status, json.dumps(data).encode())

    def do_GET(self):
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/.well-known/openid-configuration":
            self.json(
                {
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token",
                    "userinfo_endpoint": f"{ISSUER}/userinfo",
                    "jwks_uri": f"{ISSUER}/jwks",
                    "response_types_supported": ["code"],
                    "subject_types_supported": ["public"],
                    "id_token_signing_alg_values_supported": ["RS256"],
                    "grant_types_supported": ["authorization_code", "refresh_token"],
                    "token_endpoint_auth_methods_supported": [
                        "client_secret_basic",
                        "client_secret_post",
                    ],
                }
            )
        elif url.path == "/jwks":
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
            self.json({"keys": [jwk | {"kid": "dev", "use": "sig", "alg": "RS256"}]})
        elif url.path == "/authorize":
            redirect = query.get("redirect_uri", "")
            if urlsplit(redirect).hostname not in ("localhost", "127.0.0.1"):
                return self.json({"error": "redirect_uri must be local"}, 400)
            user = query.get("user")
            if user in USERS:
                code = secrets.token_urlsafe(24)
                CODES[code] = (user, query.get("nonce"))
                target = redirect + "?" + urlencode({"code": code, "state": query.get("state", "")})
                return self.reply(302, b"", Location=target)
            links = "".join(
                f'<p><a href="{html.escape("/authorize?" + urlencode(query | {"user": u}))}">'
                f"{u}</a> ({', '.join(r)})</p>"
                for u, (r, _) in USERS.items()
            )
            page = f"<h2>Development sign-in (no passwords)</h2>{links}"
            self.reply(200, page.encode(), "text/html")
        elif url.path == "/userinfo":
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            try:
                claims = jwt.decode(
                    token, KEY.public_key(), algorithms=["RS256"], audience="platformforge-api"
                )
            except jwt.PyJWTError:
                return self.json({"error": "invalid_token"}, 401)
            self.json(
                {
                    k: claims[k]
                    for k in ("sub", "preferred_username", "name", "email", "email_verified")
                }
            )
        else:
            self.json({"error": "not_found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        if self.path != "/token":
            return self.json({"error": "not_found"}, 404)
        if form.get("grant_type") == "authorization_code" and form.get("code") in CODES:
            user, nonce = CODES.pop(form["code"])
            return self.json(token_response(user, nonce))
        if form.get("grant_type") == "refresh_token" and form.get("refresh_token") in REFRESH:
            return self.json(token_response(REFRESH.pop(form["refresh_token"]), None))
        if form.get("grant_type") == "dev_user" and form.get("user") in USERS:
            return self.json(token_response(form["user"], None))
        self.json({"error": "invalid_grant"}, 400)

    def log_message(self, *args):
        pass


def main() -> None:
    global ISSUER
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8081)
    port = parser.parse_args().port
    ISSUER = f"http://localhost:{port}"
    print(f"DEVELOPMENT identity provider on {ISSUER} (no passwords, loopback only)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
