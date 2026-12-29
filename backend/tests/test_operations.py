"""Cluster visibility, GitOps publishing, idempotency and operational views."""

import subprocess

import httpx

from app.core.config import get_settings
from app.services.integrations import ArgoCD
from app.services.kubernetes import KubernetesReader, cpu_millicores, memory_mib
from tests.conftest import ADMIN, DEV, OUTSIDER
from tests.helpers import ready, request_env


def deploy(client, env_id, tag):
    return client.post(
        f"/api/v1/environments/{env_id}/deployments", json={"image_tag": tag}, headers=DEV
    )


def test_quantities_are_converted():
    assert cpu_millicores("250m") == 250
    assert cpu_millicores("1500000n") == 1.5
    assert cpu_millicores("2") == 2000
    assert memory_mib("2Gi") == 2048
    assert memory_mib("2048Ki") == 2


def fake_cluster(request: httpx.Request) -> httpx.Response:
    assert request.method == "GET"  # the adapter is read-only
    path = request.url.path
    if path.endswith("/deployments"):
        items = [
            {
                "metadata": {"name": "billing-api"},
                "spec": {"replicas": 1, "template": {"spec": {"containers": [{"image": "r/b:1"}]}}},
                "status": {"readyReplicas": 1},
            }
        ]
    elif "metrics.k8s.io" in path:
        items = [{"containers": [{"usage": {"cpu": "5m", "memory": "30Mi"}}]}]
    else:
        items = []
    return httpx.Response(200, json={"items": items})


def configured(monkeypatch, **values):
    for key, value in values.items():
        monkeypatch.setattr(get_settings(), key, value)
    return get_settings()


def test_resources_report_what_the_cluster_returns(monkeypatch):
    settings = configured(monkeypatch, kube_api_url="https://cluster", kube_api_token="t")
    view = KubernetesReader(settings, httpx.MockTransport(fake_cluster)).namespace("billing-dev")
    assert view["deployments"][0]["ready"] == 1
    assert view["usage"] == {"available": True, "cpu_millicores": 5.0, "memory_mib": 30.0}


def test_an_unreachable_cluster_is_reported_not_guessed(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("refused")

    settings = configured(monkeypatch, kube_api_url="https://cluster", kube_api_token="t")
    reader = KubernetesReader(settings, httpx.MockTransport(refuse))
    assert reader.namespace("x")["available"] is False
    assert reader.reachable() == "unreachable"


def test_resources_are_hidden_from_other_teams(client, work, app_id):
    env_id = ready(client, work, app_id, "development")
    url = f"/api/v1/environments/{env_id}/resources"
    assert client.get(url, headers=DEV).json() == {
        "available": False,
        "reason": "no cluster is connected",
    }
    assert client.get(url, headers=OUTSIDER).status_code == 404


def test_argocd_history_and_drift(monkeypatch):
    status = {
        "sync": {"status": "OutOfSync", "revisions": ["chart", "values"]},
        "health": {"status": "Healthy"},
        "resources": [{"kind": "Deployment", "name": "billing-api", "status": "OutOfSync"}],
        "history": [{"id": 0, "revisions": ["c", "a"]}, {"id": 1, "revisions": ["c", "b"]}],
    }
    settings = configured(monkeypatch, argocd_url="https://argo", argocd_token="t")
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"status": status}))
    view = ArgoCD(settings, transport).status("billing-api-development")
    assert view["drifted"] == ["Deployment/billing-api"]
    assert view["revision"] == "values"
    assert [h["revision"] for h in view["history"]] == ["b", "a"]


def test_repeating_a_deployment_is_idempotent(client, work, app_id):
    env_id = ready(client, work, app_id, "development")
    first = deploy(client, env_id, "1.0.0").json()
    assert deploy(client, env_id, "1.0.0").json()["id"] == first["id"]
    history = client.get(f"/api/v1/environments/{env_id}/deployments", headers=DEV).json()
    assert history["total"] == 1
    assert deploy(client, env_id, "1.1.0").json()["id"] != first["id"]


def test_commits_are_pushed_to_the_configured_remote(client, work, app_id, monkeypatch, tmp_path):
    remote = tmp_path / "remote.git"
    env_id = ready(client, work, app_id, "development")
    configured(monkeypatch, gitops_remote_url=str(remote), image_registry="registry.test/apps")

    failed = deploy(client, env_id, "1.0.0")  # the remote does not exist yet
    assert failed.status_code == 503

    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    assert deploy(client, env_id, "1.0.0").status_code == 201
    show = subprocess.run(
        ["git", "-C", str(remote), "show", "main:apps/billing-api/development/values.yaml"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "registry.test/apps/billing-api" in show


def test_history_and_failures_are_visible(client, work, app_id):
    request_env(client, app_id, "development")
    listed = client.get(
        f"/api/v1/provisioning-requests?application_id={app_id}", headers=DEV
    ).json()
    assert listed["total"] == 1
    assert (
        client.get("/api/v1/provisioning-requests?application_id=none", headers=DEV).json()["total"]
        == 0
    )
    work()
    overview = client.get("/api/v1/platform/overview", headers=ADMIN).json()
    assert overview["recent_failures"] == []
    assert overview["components"]["kubernetes"] == "not configured"
    metrics = client.get("/metrics").text
    assert "platformforge_queue_oldest_seconds 0.0" in metrics


def test_audit_events_name_the_actor(client):
    client.post("/api/v1/teams", json={"slug": "observers", "name": "Observers"}, headers=ADMIN)
    event = client.get("/api/v1/audit-events", headers=ADMIN).json()["items"][0]
    assert event["actor_name"] == "ada"


def test_the_approved_log_level_reaches_the_deployment(client, work, app_id):
    env_id = ready(client, work, app_id, "development")
    assert deploy(client, env_id, "1.0.0").status_code == 201
    state = (get_settings().gitops_repo_dir / "apps").glob("*/development/values.yaml")
    assert "LOG_LEVEL" in next(state).read_text()
