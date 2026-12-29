from sqlalchemy import text

from app.core.db import get_engine
from tests.conftest import ADMIN, DEV, LEAD, OTHER_KEY, OUTSIDER, auth
from tests.helpers import approve, request_env


def test_token_is_required(client):
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_rejects_wrong_signature_expiry_audience_and_issuer(client):
    for headers in (
        auth("dana", key=OTHER_KEY),
        auth("dana", exp=1),
        auth("dana", aud="another-api"),
        auth("dana", iss="https://evil.invalid"),
        {"Authorization": "Bearer not-a-token"},
    ):
        assert client.get("/api/v1/me", headers=headers).status_code == 401


def test_no_platform_role_is_forbidden(client):
    assert client.get("/api/v1/me", headers=auth("x", roles=("offline_access",))).status_code == 403


def test_admin_only_operations(client):
    body = {"slug": "search", "name": "Search"}
    assert client.post("/api/v1/teams", json=body, headers=DEV).status_code == 403
    assert client.post("/api/v1/teams", json=body, headers=LEAD).status_code == 403
    assert client.get("/api/v1/users", headers=DEV).status_code == 403
    assert client.post("/api/v1/teams", json=body, headers=ADMIN).status_code == 201


def test_other_teams_cannot_see_or_touch_an_application(client, app_id):
    assert client.get(f"/api/v1/applications/{app_id}", headers=OUTSIDER).status_code == 404
    assert client.get("/api/v1/applications", headers=OUTSIDER).json()["total"] == 0
    assert request_env(client, app_id, "development", headers=OUTSIDER).status_code == 404


def test_cannot_create_for_a_team_you_are_not_in(client, app_id):
    response = client.post(
        "/api/v1/applications",
        headers=OUTSIDER,
        json={"name": "sneaky", "team": "payments", "template_id": "node-service"},
    )
    assert response.status_code == 403


def test_approval_needs_a_lead_who_did_not_request(client, app_id):
    request_id = request_env(client, app_id, "staging", headers=LEAD).json()["id"]
    assert approve(client, request_id, headers=DEV).status_code == 403
    own = approve(client, request_id, headers=LEAD)
    assert own.status_code == 403
    assert "own request" in own.json()["error"]["message"]
    assert approve(client, request_id, headers=auth("lin", ("team-lead",))).status_code == 200


def test_audit_log_is_append_only_in_the_database(client, app_id):
    for statement in ("UPDATE audit_events SET actor='x'", "DELETE FROM audit_events"):
        try:
            with get_engine().begin() as connection:
                connection.execute(text(statement))
        except Exception as exc:
            assert "append-only" in str(exc)
        else:
            raise AssertionError("audit history was modified")


def test_developer_sees_only_own_audit_events(client, app_id):
    actors = {e["actor"] for e in client.get("/api/v1/audit-events", headers=DEV).json()["items"]}
    assert actors == {"dana"}
    assert client.get("/api/v1/audit-events", headers=ADMIN).json()["total"] >= 2
