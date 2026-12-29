from datetime import timedelta

from app.core.config import get_settings
from app.core.db import session_factory
from app.models import ProvisioningRequest, now
from app.services.executors import DryRunExecutor, PermanentError, TransientError
from app.services.provisioning import claim_next
from tests.conftest import ADMIN, ADMIN2, DEV
from tests.helpers import approve, environment, get_request, ready, request_env


class Flaky(DryRunExecutor):
    def __init__(self, failures, error=TransientError):
        self.failures, self.error = failures, error

    def apply(self, spec, plan):
        if self.failures:
            self.failures -= 1
            raise self.error("cluster unavailable")
        return "applied"


class Destructive(DryRunExecutor):
    def plan(self, spec):
        plan = super().plan(spec)
        plan["changes"][0]["actions"] = ["delete", "create"]
        return plan


def test_development_is_provisioned_asynchronously(client, work, app_id):
    response = request_env(client, app_id, "development")
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert work() == 1
    detail = get_request(client, response.json()["id"])
    assert detail["status"] == "succeeded"
    assert any("policy check passed" in line["message"] for line in detail["logs"])
    env = environment(client, app_id, "development")
    assert (env["status"], env["execution_mode"]) == ("ready", "dry-run")


def test_duplicate_requests_are_rejected(client, app_id):
    assert request_env(client, app_id, "development").status_code == 202
    assert request_env(client, app_id, "development").status_code == 409


def test_production_needs_staging_justification_approval_and_plan_review(client, work, app_id):
    why = {"justification": "launching billing to customers"}
    assert request_env(client, app_id, "production", **why).status_code == 409
    ready(client, work, app_id, "staging")
    assert request_env(client, app_id, "production").status_code == 422

    request_id = request_env(client, app_id, "production", **why).json()["id"]
    assert work() == 0  # nothing happens before approval
    assert approve(client, request_id).status_code == 200
    work()
    detail = get_request(client, request_id)
    assert detail["status"] == "awaiting_plan_review"
    assert environment(client, app_id, "production")["status"] != "ready"

    assert approve(client, request_id, plan_hash=detail["plan_hash"]).status_code == 403
    assert approve(client, request_id, headers=ADMIN, plan_hash="0" * 64).status_code == 409
    assert (
        approve(client, request_id, headers=ADMIN2, plan_hash=detail["plan_hash"]).status_code
        == 200
    )
    work()
    assert get_request(client, request_id)["status"] == "succeeded"


def test_rejection_is_terminal_and_allows_a_new_request(client, work, app_id):
    request_id = request_env(client, app_id, "staging").json()["id"]
    response = approve(client, request_id, approve=False, reason="not yet")
    assert response.json()["status"] == "rejected"
    assert approve(client, request_id).status_code == 409
    assert work() == 0
    assert request_env(client, app_id, "staging").status_code == 202


def test_transient_failures_are_retried(client, work, app_id):
    request_id = request_env(client, app_id, "development").json()["id"]
    assert work(Flaky(failures=2)) == 3
    detail = get_request(client, request_id)
    assert (detail["status"], detail["attempts"]) == ("succeeded", 3)


def test_exhausted_retries_fail_and_can_be_retried_manually(client, work, app_id):
    request_id = request_env(client, app_id, "development").json()["id"]
    work(Flaky(failures=99))
    assert get_request(client, request_id)["status"] == "failed"
    assert environment(client, app_id, "development")["status"] == "failed"
    url = f"/api/v1/provisioning-requests/{request_id}/retry"
    assert client.post(url, headers=DEV).status_code == 200
    work()
    assert get_request(client, request_id)["status"] == "succeeded"


def test_permanent_and_policy_failures_are_not_retried(client, work, app_id):
    request_id = request_env(client, app_id, "development").json()["id"]
    assert work(Destructive()) == 1
    detail = get_request(client, request_id)
    assert detail["status"] == "failed"
    assert "would be destroyed" in detail["error"]
    client.post(f"/api/v1/provisioning-requests/{request_id}/retry", headers=DEV)
    assert work(Flaky(failures=1, error=PermanentError)) == 1


def test_unexpected_errors_do_not_leak_details(client, work, app_id):
    class Broken(DryRunExecutor):
        def plan(self, spec):
            raise RuntimeError("password=hunter2")

    request_id = request_env(client, app_id, "development").json()["id"]
    work(Broken())
    detail = get_request(client, request_id)
    assert detail["status"] == "failed"
    assert "hunter2" not in str(detail)


def test_two_workers_never_claim_the_same_job(client, app_id):
    request_env(client, app_id, "development")
    with session_factory()() as first, session_factory()() as second:
        assert claim_next(first, get_settings()) is not None
        assert claim_next(second, get_settings()) is None


def test_expired_lease_is_recovered(client, work, app_id):
    request_id = request_env(client, app_id, "development").json()["id"]
    with session_factory()() as db:
        claim_next(db, get_settings())  # this worker then "dies"
        db.get(ProvisioningRequest, request_id).lease_until = now() - timedelta(seconds=1)
        db.commit()
    work()
    detail = get_request(client, request_id)
    assert detail["status"] == "succeeded"
    assert any("lease expired" in line["message"] for line in detail["logs"])
