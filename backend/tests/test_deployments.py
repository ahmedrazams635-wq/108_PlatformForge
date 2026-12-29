import subprocess

import httpx
import yaml

from app.core.config import get_settings
from app.services.integrations import ArgoCD, Vault, vault_policy
from tests.conftest import ADMIN, DEV, LEAD
from tests.helpers import ready


def deploy(client, env_id, tag, headers=DEV):
    return client.post(
        f"/api/v1/environments/{env_id}/deployments", json={"image_tag": tag}, headers=headers
    )


def values(tier):
    path = get_settings().gitops_repo_dir / f"apps/billing-api/{tier}/values.yaml"
    return yaml.safe_load(path.read_text())


def test_deploy_promote_and_rollback_are_git_commits(client, work, app_id):
    dev = ready(client, work, app_id, "development")
    first = deploy(client, dev, "1.0.0").json()
    deploy(client, dev, "1.1.0")
    assert values("development")["image"]["tag"] == "1.1.0"

    staging = ready(client, work, app_id, "staging")
    assert deploy(client, staging, "9.9.9").status_code == 409  # promotion only
    promoted = client.post(f"/api/v1/environments/{staging}/promote", headers=DEV)
    assert promoted.json()["image_tag"] == "1.1.0"

    rolled = client.post(
        f"/api/v1/environments/{dev}/rollback", json={"deployment_id": first["id"]}, headers=DEV
    )
    assert rolled.status_code == 201
    assert values("development")["image"]["tag"] == "1.0.0"
    log = subprocess.run(
        ["git", "-C", str(get_settings().gitops_repo_dir), "log", "--oneline"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert len(log.splitlines()) == 4
    history = client.get(f"/api/v1/environments/{dev}/deployments", headers=DEV).json()
    assert [d["kind"] for d in history["items"]] == ["rollback", "deploy", "deploy"]


def test_mutable_tags_and_unready_environments_are_refused(client, work, app_id):
    dev = ready(client, work, app_id, "development")
    for tag in ("latest", "bad tag", "../x"):
        assert deploy(client, dev, tag).status_code == 422


def test_secret_references_never_hold_values(client, work, app_id):
    dev = ready(client, work, app_id, "development")
    url = f"/api/v1/environments/{dev}/secret-refs"
    assert (
        client.post(url, json={"name": "DB_PASSWORD", "value": "x"}, headers=DEV).status_code == 422
    )
    body = client.post(url, json={"name": "DB_PASSWORD"}, headers=LEAD).json()
    assert body["secret_refs"] == ["secret/data/apps/billing-api/development/DB_PASSWORD"]
    deploy(client, dev, "1.0.0")
    assert values("development")["secretRefs"] == body["secret_refs"]


def test_sync_status_is_unavailable_when_argocd_is_not_configured(client, work, app_id):
    dev = ready(client, work, app_id, "development")
    status = client.get(f"/api/v1/environments/{dev}/sync-status", headers=DEV).json()
    assert status == {"available": False, "reason": "Argo CD is not configured"}


def test_overview_reports_allocations_not_invented_usage(client, work, app_id):
    ready(client, work, app_id, "development")
    body = client.get("/api/v1/platform/overview", headers=ADMIN).json()
    assert body["active_environments"] == 1
    assert body["allocated_quota"]["cpu"] == 2
    assert body["measured_usage"]["available"] is False
    assert 'platformforge_environments{status="ready",tier="development"} 1.0' in (
        client.get("/metrics").text
    )


def test_argocd_adapter_reports_drift():
    settings = get_settings().model_copy(
        update={"argocd_url": "https://argocd.invalid", "argocd_token": "test"}
    )
    payload = {
        "status": {
            "sync": {"status": "OutOfSync", "revision": "abc"},
            "health": {"status": "Healthy"},
            "resources": [{"kind": "Deployment", "name": "billing-api", "status": "OutOfSync"}],
        }
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    status = ArgoCD(settings, transport).status("billing-api-development")
    assert status["drifted"] == ["Deployment/billing-api"]
    down = httpx.MockTransport(lambda request: httpx.Response(500))
    assert ArgoCD(settings, down).status("x")["available"] is False


def test_vault_access_is_scoped_to_one_app_and_environment():
    assert 'path "secret/data/apps/a/staging/*"' in vault_policy("a", "staging")
    sent = []

    def handler(request):
        sent.append((request.method, request.url.path, request.content.decode()))
        return httpx.Response(204)

    settings = get_settings().model_copy(
        update={"vault_addr": "https://vault.invalid", "vault_token": "test"}
    )
    Vault(settings, httpx.MockTransport(handler)).ensure_access("a", "staging", "a-stg")
    assert [s[1] for s in sent] == [
        "/v1/sys/policies/acl/a-staging",
        "/v1/auth/kubernetes/role/a-staging",
    ]
    assert '"bound_service_account_namespaces":["a-stg"]' in sent[1][2].replace(" ", "")
