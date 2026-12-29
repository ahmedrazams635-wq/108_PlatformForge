#!/usr/bin/env python3
"""End-to-end demo against a running API, worker and dev_oidc.py.

Creates an application from a template, provisions development and staging, deploys,
promotes and rolls back through Git. With the default dry-run executor no
infrastructure changes and no cluster is contacted.
"""

import argparse
import sys
import time

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://localhost:8000/api/v1")
    parser.add_argument("--issuer", default="http://localhost:8081")
    parser.add_argument("--name", default=f"demo-{int(time.time()) % 100000}")
    args = parser.parse_args()

    def client(user: str) -> httpx.Client:
        response = httpx.post(f"{args.issuer}/token", data={"grant_type": "dev_user", "user": user})
        token = response.raise_for_status().json()["access_token"]
        return httpx.Client(base_url=args.api, headers={"Authorization": f"Bearer {token}"})

    dev, lead, admin = client("dana"), client("lee"), client("ada")

    def ok(response: httpx.Response):
        if response.is_error:
            sys.exit(f"FAILED {response.request.url}: {response.text}")
        return response.json()

    team = admin.post("/teams", json={"slug": "payments", "name": "Payments"})
    if team.status_code != 409:
        ok(team)
    app = ok(
        dev.post(
            "/applications",
            json={"name": args.name, "team": "payments", "template_id": "python-fastapi"},
        )
    )
    print(f"1. created {app['name']} from python-fastapi")

    def provision(tier: str) -> str:
        request = ok(dev.post(f"/applications/{app['id']}/environments", json={"tier": tier}))
        if request["status"] == "pending_approval":
            ok(
                lead.post(
                    f"/provisioning-requests/{request['id']}/decision", json={"approve": True}
                )
            )
        for _ in range(60):
            state = ok(dev.get(f"/provisioning-requests/{request['id']}"))
            if state["status"] in ("succeeded", "failed"):
                break
            time.sleep(1)
        if state["status"] != "succeeded":
            sys.exit(f"provisioning {tier}: {state['status']} (is the worker running?)")
        print(f"   {tier}: {state['status']} [{state['plan']['mode']}]")
        envs = ok(dev.get(f"/applications/{app['id']}"))["environments"]
        return next(e["id"] for e in envs if e["tier"] == tier)

    print("2. provisioning")
    development, staging = provision("development"), provision("staging")
    first = ok(dev.post(f"/environments/{development}/deployments", json={"image_tag": "1.0.0"}))
    ok(dev.post(f"/environments/{development}/deployments", json={"image_tag": "1.1.0"}))
    print(f"3. deployed 1.0.0 and 1.1.0 to development (git {first['git_revision'][:8]})")
    promoted = ok(dev.post(f"/environments/{staging}/promote"))
    print(f"4. promoted {promoted['image_tag']} to staging")
    back = ok(
        dev.post(f"/environments/{development}/rollback", json={"deployment_id": first["id"]})
    )
    print(f"5. rolled development back to {back['image_tag']}")
    sync = ok(dev.get(f"/environments/{development}/sync-status"))
    print(f"6. Argo CD: {sync.get('sync') or sync['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
