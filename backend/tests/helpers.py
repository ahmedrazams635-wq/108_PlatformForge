from tests.conftest import ADMIN, DEV, LEAD


def request_env(client, app_id, tier, headers=DEV, **body):
    return client.post(
        f"/api/v1/applications/{app_id}/environments", json={"tier": tier, **body}, headers=headers
    )


def approve(client, request_id, headers=LEAD, **body):
    return client.post(
        f"/api/v1/provisioning-requests/{request_id}/decision",
        json={"approve": True, **body},
        headers=headers,
    )


def get_request(client, request_id):
    return client.get(f"/api/v1/provisioning-requests/{request_id}", headers=ADMIN).json()


def environment(client, app_id, tier):
    app = client.get(f"/api/v1/applications/{app_id}", headers=DEV).json()
    return next(e for e in app["environments"] if e["tier"] == tier)


def ready(client, work, app_id, tier):
    response = request_env(client, app_id, tier)
    assert response.status_code == 202, response.text
    if tier != "development":
        assert approve(client, response.json()["id"]).status_code == 200
    work()
    env = environment(client, app_id, tier)
    assert env["status"] == "ready", env
    return env["id"]
