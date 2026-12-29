#!/usr/bin/env python3
"""Create the demo users in a LOCAL Keycloak realm.

Passwords come from DEMO_PASSWORD and the admin password from
KC_BOOTSTRAP_ADMIN_PASSWORD; neither is stored in the repository.
"""

import argparse
import os
import sys

import httpx

USERS = {
    "dana": ("developer", ["payments"]),
    "lee": ("team-lead", ["payments"]),
    "ada": ("platform-admin", []),
    "alan": ("platform-admin", []),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8080")
    args = parser.parse_args()
    if not args.url.startswith(("http://localhost", "http://127.0.0.1")):
        sys.exit("demo users are only for a local Keycloak")

    grant = {
        "grant_type": "password",
        "client_id": "admin-cli",
        "username": os.environ.get("KC_BOOTSTRAP_ADMIN_USERNAME", "admin"),
        "password": os.environ["KC_BOOTSTRAP_ADMIN_PASSWORD"],
    }
    token = httpx.post(f"{args.url}/realms/master/protocol/openid-connect/token", data=grant)
    headers = {"Authorization": f"Bearer {token.raise_for_status().json()['access_token']}"}
    api = httpx.Client(base_url=f"{args.url}/admin/realms/platformforge", headers=headers)

    groups = {g["name"]: g["id"] for g in api.get("/groups").raise_for_status().json()}
    for name, (role, teams) in USERS.items():
        created = api.post(
            "/users",
            json={
                "username": name,
                "enabled": True,
                "email": f"{name}@example.invalid",
                "emailVerified": True,
                "firstName": name.title(),
                "lastName": "Demo",
                "credentials": [
                    {
                        "type": "password",
                        "value": os.environ["DEMO_PASSWORD"],
                        "temporary": False,
                    }
                ],
            },
        )
        if created.status_code not in (201, 409):
            created.raise_for_status()
        user_id = api.get("/users", params={"username": name, "exact": True}).json()[0]["id"]
        representation = api.get(f"/roles/{role}").raise_for_status().json()
        api.post(f"/users/{user_id}/role-mappings/realm", json=[representation]).raise_for_status()
        for team in teams:
            api.put(f"/users/{user_id}/groups/{groups[team]}").raise_for_status()
        print(f"{name}: {role} {teams}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
