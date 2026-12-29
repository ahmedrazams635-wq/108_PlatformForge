from tests.conftest import ADMIN, DEV


def test_health_and_docs(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").status_code == 200
    assert "/api/v1/applications" in client.get("/openapi.json").json()["paths"]


def test_errors_share_one_shape(client, app_id):
    for response in (
        client.post("/api/v1/applications", json={"name": "x"}, headers=DEV),
        client.get("/api/v1/applications/missing", headers=DEV),
        client.get("/nope"),
    ):
        error = response.json()["error"]
        assert error["code"] and error["message"] and error["request_id"]


def test_pagination_and_filtering(client, app_id):
    for name in ("ledger", "invoices"):
        client.post(
            "/api/v1/applications",
            headers=DEV,
            json={"name": name, "team": "payments", "template_id": "node-service"},
        )
    page = client.get("/api/v1/applications?limit=2&offset=2", headers=DEV).json()
    assert (page["total"], len(page["items"])) == (3, 1)
    assert client.get("/api/v1/applications?q=ledg", headers=DEV).json()["total"] == 1
    assert client.get("/api/v1/applications?q=%25", headers=DEV).json()["total"] == 0
    assert client.get("/api/v1/applications?limit=1000", headers=ADMIN).status_code == 422


def test_duplicate_application_name(client, app_id):
    response = client.post(
        "/api/v1/applications",
        headers=DEV,
        json={"name": "billing-api", "team": "payments", "template_id": "python-fastapi"},
    )
    assert response.status_code == 409
