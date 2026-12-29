from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoints():
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_index_names_the_service(monkeypatch):
    monkeypatch.setenv("APP_ENVIRONMENT", "development")
    assert client.get("/").json() == {"service": "${{ values.name }}", "environment": "development"}
