"""Tests run against a real PostgreSQL database (schema built by the migrations)."""

import os
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

DB_URL = os.environ.get(
    "PF_TEST_DATABASE_URL",
    "postgresql+psycopg://platformforge@localhost:5432/platformforge_test",
)
os.environ["PF_DATABASE_URL"] = DB_URL

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core import security  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.db import get_engine, session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.executors import DryRunExecutor  # noqa: E402
from app.services.provisioning import run_once  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session", autouse=True)
def schema():
    with get_engine().begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "workspace_dir", tmp_path / "workspace")
    monkeypatch.setattr(settings, "gitops_repo_dir", tmp_path / "gitops")
    monkeypatch.setattr(settings, "retry_backoff_seconds", 0)
    # Real signature, issuer, audience and expiry checks; only key lookup is local.
    monkeypatch.setattr(security, "signing_key", lambda token, s: KEY.public_key())
    yield
    with get_engine().begin() as connection:
        connection.execute(text("ALTER TABLE audit_events DISABLE TRIGGER USER"))
        connection.execute(
            text(
                "TRUNCATE audit_events, deployments, provisioning_logs, provisioning_requests,"
                " environments, applications, teams, users RESTART IDENTITY CASCADE"
            )
        )
        connection.execute(text("ALTER TABLE audit_events ENABLE TRIGGER USER"))


def token(sub, roles=("developer",), teams=("payments",), key=KEY, **overrides):
    settings = get_settings()
    claims = {
        "sub": sub,
        "preferred_username": sub,
        "iss": settings.oidc_issuer,
        "aud": settings.oidc_audience,
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "realm_access": {"roles": list(roles)},
        "groups": [f"/{t}" for t in teams],
    } | overrides
    return jwt.encode(claims, key, algorithm="RS256")


def auth(sub, roles=("developer",), teams=("payments",), **kw):
    return {"Authorization": f"Bearer {token(sub, roles, teams, **kw)}"}


DEV = auth("dana")
LEAD = auth("lee", ("team-lead",))
ADMIN = auth("ada", ("platform-admin",), ())
ADMIN2 = auth("alan", ("platform-admin",), ())
OUTSIDER = auth("omar", ("team-lead",), ("search",))


@pytest.fixture
def client():
    return TestClient(create_app())


@pytest.fixture
def work():
    """Process queued jobs the way the worker does."""

    def _work(executor=None):
        count = 0
        while True:
            with session_factory()() as db:
                if not run_once(db, executor or DryRunExecutor(), get_settings()):
                    return count
            count += 1

    return _work


@pytest.fixture
def app_id(client):
    assert (
        client.post(
            "/api/v1/teams", json={"slug": "payments", "name": "Payments"}, headers=ADMIN
        ).status_code
        == 201
    )
    response = client.post(
        "/api/v1/applications",
        json={"name": "billing-api", "team": "payments", "template_id": "python-fastapi"},
        headers=DEV,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]
