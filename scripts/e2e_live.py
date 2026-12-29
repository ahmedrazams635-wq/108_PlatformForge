#!/usr/bin/env python3
"""End-to-end check against a LIVE stack: Keycloak, API, worker, cluster and Argo CD.

Signs in through the real authorisation-code flow, provisions three tiers with their
approvals, then deploys, promotes and rolls back through Git, and checks in the cluster
view that each change actually runs. Exits non-zero on the first failure.

Needs DEMO_PASSWORD and PORTAL_CLIENT_SECRET, the users from keycloak_users.py, and
images "<registry>/<name>:<tag>" for both tags available to the cluster.
"""

import argparse
import base64
import html
import os
import re
import subprocess
import sys
import time
import urllib.parse

import httpx

REDIRECT = "http://localhost:7007/api/auth/oidc/handler/frame"


def sign_in(issuer: str, user: str) -> str:
    base = f"{issuer}/protocol/openid-connect"
    with httpx.Client() as client:
        page = client.get(
            f"{base}/auth",
            params={
                "client_id": "platformforge-portal",
                "response_type": "code",
                "redirect_uri": REDIRECT,
                "scope": "openid profile email",
                "state": base64.urlsafe_b64encode(os.urandom(12)).decode(),
            },
        )
        action = html.unescape(re.search(r'action="([^"]+)"', page.text).group(1))
        # Keycloak marks its cookies Secure, so carry them by hand on loopback HTTP.
        cookies = "; ".join(f"{c.name}={c.value}" for c in client.cookies.jar)
        reply = client.post(
            action,
            data={"username": user, "password": os.environ["DEMO_PASSWORD"]},
            headers={"Cookie": cookies},
        )
        if reply.status_code != 302:
            sys.exit(f"FAIL: sign-in as {user} was refused")
        query = urllib.parse.urlsplit(reply.headers["location"]).query
        tokens = client.post(
            f"{base}/token",
            data={
                "grant_type": "authorization_code",
                "code": urllib.parse.parse_qs(query)["code"][0],
                "redirect_uri": REDIRECT,
                "client_id": "platformforge-portal",
                "client_secret": os.environ["PORTAL_CLIENT_SECRET"],
            },
        )
        return tokens.raise_for_status().json()["access_token"]


class Platform:
    def __init__(self, api: str, issuer: str):
        self.api, self.issuer, self.tokens = api, issuer, {}

    def call(self, user: str, method: str, path: str, expect=(200, 201, 202), **kwargs):
        token, expires = self.tokens.get(user, (None, 0))
        if expires < time.time():
            token = sign_in(self.issuer, user)
            self.tokens[user] = (token, time.time() + 600)
        response = httpx.request(
            method,
            self.api + path,
            headers={"Authorization": f"Bearer {token}"},
            timeout=30,
            **kwargs,
        )
        if response.status_code not in expect:
            sys.exit(f"FAIL: {user} {method} {path}: {response.status_code} {response.text}")
        return response.json()


def check(label: str, condition: bool, detail: object = "") -> None:
    print(f"{'PASS' if condition else 'FAIL'}: {label}", flush=True)
    if not condition:
        sys.exit(str(detail))


def wait_for(read, done, seconds: int):
    end = time.time() + seconds
    value = read()
    while not done(value) and time.time() < end:
        time.sleep(3)
        value = read()
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://localhost:8000/api/v1")
    parser.add_argument("--issuer", default="http://localhost:8080/realms/platformforge")
    parser.add_argument("--name", default=f"e2e-{int(time.time()) % 100000}")
    parser.add_argument("--tags", nargs=2, default=["0.1.0", "0.2.0"])
    parser.add_argument("--kubectl", help='e.g. "kubectl" or "k3s kubectl"; enables drift check')
    args = parser.parse_args()
    platform = Platform(args.api, args.issuer)
    call = platform.call
    first, second = args.tags

    for slug in ("payments",):
        call(
            "ada",
            "POST",
            "/teams",
            (201, 409),
            json={"slug": slug, "name": slug.title()},
        )
    app = call(
        "dana",
        "POST",
        "/applications",
        json={"name": args.name, "team": "payments", "template_id": "node-service"},
    )
    check(f"application {args.name} created from a template", True)

    def environment(tier: str) -> str:
        envs = call("dana", "GET", f"/applications/{app['id']}")["environments"]
        return next(e["id"] for e in envs if e["tier"] == tier)

    def provision(tier: str) -> None:
        request = call(
            "dana",
            "POST",
            f"/applications/{app['id']}/environments",
            json={"tier": tier, "justification": "end-to-end verification run"},
        )
        path = f"/provisioning-requests/{request['id']}"
        if request["status"] == "pending_approval":
            call("dana", "POST", f"{path}/decision", (403,), json={"approve": True})
            call("lee", "POST", f"{path}/decision", json={"approve": True})

        def read():
            return call("dana", "GET", path)

        settled = ("succeeded", "failed", "awaiting_plan_review")
        state = wait_for(read, lambda s: s["status"] in settled, 300)
        if state["status"] == "awaiting_plan_review":
            call(
                "ada",
                "POST",
                f"{path}/decision",
                json={"approve": True, "plan_hash": state["plan_hash"]},
            )
            state = wait_for(read, lambda s: s["status"] in ("succeeded", "failed"), 300)
        check(
            f"{tier} provisioned [{state['plan']['mode']}]",
            state["status"] == "succeeded",
            state,
        )

    def running(tier: str, tag: str) -> None:
        env = environment(tier)

        def read():
            return (
                call("dana", "GET", f"/environments/{env}/sync-status"),
                call("dana", "GET", f"/environments/{env}/resources"),
            )

        def done(value):
            status, resources = value
            workloads = resources.get("deployments") or []
            return (
                status.get("sync") == "Synced"
                and status.get("health") == "Healthy"
                and bool(workloads)
                and workloads[0]["image"].endswith(f":{tag}")
                and workloads[0]["ready"] >= 1
            )

        # Argo CD polls Git every three minutes unless a webhook tells it sooner.
        value = wait_for(read, done, 420)
        check(f"{tier} runs {tag}, Synced and Healthy", done(value), value)

    for tier in ("development", "staging", "production"):
        provision(tier)

    development = environment("development")
    original = call(
        "dana",
        "POST",
        f"/environments/{development}/deployments",
        json={"image_tag": first},
    )
    running("development", first)
    for tier, user in (("staging", "dana"), ("production", "lee")):
        call(user, "POST", f"/environments/{environment(tier)}/promote")
        running(tier, first)
    call("dana", "POST", f"/environments/{environment('production')}/promote", (403,))
    check("a developer cannot promote to production", True)

    call(
        "dana",
        "POST",
        f"/environments/{development}/deployments",
        json={"image_tag": second},
    )
    running("development", second)
    call(
        "dana",
        "POST",
        f"/environments/{development}/rollback",
        json={"deployment_id": original["id"]},
    )
    running("development", first)

    if args.kubectl:
        namespace = f"{args.name}-dev"
        scale = [*args.kubectl.split(), "-n", namespace, "scale", f"deploy/{args.name}"]
        subprocess.run([*scale, "--replicas=2"], check=True)  # noqa: S603 - operator-given argv, no shell
        status = wait_for(
            lambda: call("dana", "GET", f"/environments/{development}/sync-status"),
            lambda s: s.get("sync") == "OutOfSync",
            120,
        )
        check(
            "a manual cluster change is reported as drift",
            status["sync"] == "OutOfSync",
            status,
        )
        subprocess.run([*scale, "--replicas=1"], check=True)  # noqa: S603 - operator-given argv, no shell

    actions = {e["action"] for e in call("ada", "GET", "/audit-events?limit=100")["items"]}
    wanted = {"application.created", "provisioning.approved", "deployment.rollback"}
    check("audit trail records the run", wanted <= actions, actions)
    return 0


if __name__ == "__main__":
    sys.exit(main())
