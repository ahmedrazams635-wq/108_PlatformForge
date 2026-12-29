"""Environments, provisioning, deployments, secrets, audit and platform overview."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import views
from app.api.deps import (
    Paging,
    argocd,
    get_application,
    get_environment,
    get_request,
    gitops_repo,
    kube,
    paginate,
    vault,
)
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import Conflict
from app.core.security import (
    TEAM_LEAD,
    Principal,
    current_user,
    require_lead,
    require_member,
    visible_team_ids,
)
from app.models import (
    Application,
    AuditEvent,
    Deployment,
    Environment,
    ProvisioningRequest,
    RequestStatus,
    Tier,
    User,
)
from app.schemas import (
    AuditOut,
    DecisionIn,
    DeployIn,
    DeploymentOut,
    EnvironmentIn,
    EnvironmentOut,
    Page,
    RequestDetail,
    RequestOut,
    RollbackIn,
    SecretRefIn,
)
from app.services import audit, deployments, provisioning, templates
from app.services.executors import QUOTAS
from app.services.gitops import GitOpsRepository
from app.services.integrations import ArgoCD, Vault, secret_path
from app.services.kubernetes import KubernetesReader

router = APIRouter()


def _scoped_environments(db: Session, user: Principal):
    query = select(Environment).join(Application)
    allowed = visible_team_ids(db, user)
    return query if allowed is None else query.where(Application.team_id.in_(allowed))


def _scoped_requests(db: Session, user: Principal):
    query = select(ProvisioningRequest).join(Environment).join(Application)
    allowed = visible_team_ids(db, user)
    return query if allowed is None else query.where(Application.team_id.in_(allowed))


@router.get("/environments", response_model=Page[EnvironmentOut], tags=["environments"])
def environments(
    tier: Tier | None = None,
    status: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    query = _scoped_environments(db, user).order_by(Environment.namespace)
    if tier:
        query = query.where(Environment.tier == tier)
    if status:
        query = query.where(Environment.status == status)
    return paginate(db, query, paging, views.environment)


@router.post(
    "/applications/{app_id}/environments",
    response_model=RequestOut,
    status_code=202,
    tags=["provisioning"],
)
def request_environment(
    body: EnvironmentIn,
    app: Application = Depends(get_application),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    req = provisioning.request_environment(db, user, app, body.tier, body.size, body.justification)
    return views.request(req)


@router.get("/provisioning-requests", response_model=Page[RequestOut], tags=["provisioning"])
def requests(
    status: RequestStatus | None = None,
    application_id: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    query = _scoped_requests(db, user).order_by(ProvisioningRequest.created_at.desc())
    if status:
        query = query.where(ProvisioningRequest.status == status)
    if application_id:
        query = query.where(Environment.application_id == application_id)
    return paginate(db, query, paging, views.request)


@router.get("/provisioning-requests/{req_id}", response_model=RequestDetail, tags=["provisioning"])
def request_detail(req: ProvisioningRequest = Depends(get_request)):
    return views.request(req, detail=True)


@router.post(
    "/provisioning-requests/{req_id}/decision", response_model=RequestOut, tags=["provisioning"]
)
def decision(
    body: DecisionIn,
    req: ProvisioningRequest = Depends(get_request),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    # Row lock so two reviewers cannot both act on the same state.
    db.refresh(req, with_for_update={"of": ProvisioningRequest})
    return views.request(
        provisioning.decide(db, user, req, body.approve, body.reason, body.plan_hash)
    )


@router.post(
    "/provisioning-requests/{req_id}/cancel", response_model=RequestOut, tags=["provisioning"]
)
def cancel(
    req: ProvisioningRequest = Depends(get_request),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    db.refresh(req, with_for_update={"of": ProvisioningRequest})
    return views.request(provisioning.cancel(db, user, req))


@router.post(
    "/provisioning-requests/{req_id}/retry", response_model=RequestOut, tags=["provisioning"]
)
def retry(
    req: ProvisioningRequest = Depends(get_request),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    db.refresh(req, with_for_update={"of": ProvisioningRequest})
    return views.request(provisioning.retry(db, user, req))


def _template(settings: Settings, env: Environment):
    return templates.get_template(settings.templates_dir, env.application.template_id)


@router.post(
    "/environments/{env_id}/deployments",
    response_model=DeploymentOut,
    status_code=201,
    tags=["deployments"],
)
def deploy(
    body: DeployIn,
    env: Environment = Depends(get_environment),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
    repo: GitOpsRepository = Depends(gitops_repo),
    settings: Settings = Depends(get_settings),
):
    return deployments.deploy(
        db, user, env, repo, _template(settings, env), body.image_tag, settings.image_registry
    )


@router.post(
    "/environments/{env_id}/promote",
    response_model=DeploymentOut,
    status_code=201,
    tags=["deployments"],
)
def promote(
    env: Environment = Depends(get_environment),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
    repo: GitOpsRepository = Depends(gitops_repo),
    settings: Settings = Depends(get_settings),
):
    return deployments.promote(
        db, user, env, repo, _template(settings, env), settings.image_registry
    )


@router.post(
    "/environments/{env_id}/rollback",
    response_model=DeploymentOut,
    status_code=201,
    tags=["deployments"],
)
def rollback(
    body: RollbackIn,
    env: Environment = Depends(get_environment),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
    repo: GitOpsRepository = Depends(gitops_repo),
    settings: Settings = Depends(get_settings),
):
    return deployments.rollback(
        db, user, env, repo, _template(settings, env), body.deployment_id, settings.image_registry
    )


@router.get(
    "/environments/{env_id}/deployments", response_model=Page[DeploymentOut], tags=["deployments"]
)
def deployment_history(
    env: Environment = Depends(get_environment),
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
):
    query = (
        select(Deployment)
        .where(Deployment.environment_id == env.id)
        .order_by(Deployment.created_at.desc())
    )
    return paginate(db, query, paging)


@router.get("/environments/{env_id}/sync-status", tags=["deployments"])
def sync_status(env: Environment = Depends(get_environment), client: ArgoCD = Depends(argocd)):
    return client.status(f"{env.application.name}-{env.tier}")


@router.get("/environments/{env_id}/resources", tags=["environments"])
def resources(
    env: Environment = Depends(get_environment), reader: KubernetesReader = Depends(kube)
):
    return reader.namespace(env.namespace)


@router.post(
    "/environments/{env_id}/secret-refs",
    response_model=EnvironmentOut,
    status_code=201,
    tags=["secrets"],
)
def add_secret_ref(
    body: SecretRefIn,
    env: Environment = Depends(get_environment),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    """Stores only a reference. Values are written to Vault directly by their owner."""
    team = env.application.team
    (require_lead if env.tier == Tier.PRODUCTION else require_member)(user, team)
    reference = f"{secret_path(env.application.name, env.tier)}/{body.name}"
    if reference in env.secret_refs:
        raise Conflict("that secret is already referenced")
    env.secret_refs = [*env.secret_refs, reference]
    audit.record(db, user.subject, "secret.referenced", reference, team.id)
    db.commit()
    return views.environment(env)


@router.get("/audit-events", response_model=Page[AuditOut], tags=["audit"])
def audit_events(
    action: str | None = Query(None, max_length=60),
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    query = select(AuditEvent).order_by(AuditEvent.id.desc())
    if not user.is_admin:
        if TEAM_LEAD not in user.roles:
            query = query.where(AuditEvent.actor == user.subject)
        else:
            query = query.where(AuditEvent.team_id.in_(visible_team_ids(db, user)))
    if action:
        query = query.where(AuditEvent.action == action)
    page = paginate(db, query, paging)
    subjects = {event.actor for event in page["items"]}
    names = dict(
        db.execute(select(User.subject, User.username).where(User.subject.in_(subjects))).all()
    )
    page["items"] = [
        AuditOut.model_validate(event).model_copy(update={"actor_name": names.get(event.actor)})
        for event in page["items"]
    ]
    return page


@router.get("/platform/overview", tags=["platform"])
def overview(
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
    settings: Settings = Depends(get_settings),
    repo: GitOpsRepository = Depends(gitops_repo),
    reader: KubernetesReader = Depends(kube),
    delivery: ArgoCD = Depends(argocd),
    secrets: Vault = Depends(vault),
):
    def counts(query, column):
        sub = query.subquery()
        rows = db.execute(select(sub.c[column], func.count()).group_by(sub.c[column]))
        return {key: value for key, value in rows}

    envs = db.scalars(_scoped_environments(db, user)).unique().all()
    ready = [e for e in envs if e.status == "ready"]
    failures = db.scalars(
        _scoped_requests(db, user)
        .where(ProvisioningRequest.status == RequestStatus.FAILED)
        .order_by(ProvisioningRequest.updated_at.desc())
        .limit(5)
    ).unique()
    ids = {e.id: e for e in envs}
    recent = db.scalars(
        select(Deployment)
        .where(Deployment.environment_id.in_(ids))
        .order_by(Deployment.created_at.desc())
        .limit(5)
    )
    return {
        "requests_by_status": counts(_scoped_requests(db, user), "status"),
        "environments_by_status": counts(_scoped_environments(db, user), "status"),
        "active_environments": len(ready),
        "recent_failures": [
            {
                "id": r.id,
                "namespace": r.environment.namespace,
                "error": r.error,
                "updated_at": r.updated_at,
            }
            for r in failures
        ],
        "recent_deployments": [
            {
                "namespace": ids[d.environment_id].namespace,
                "kind": d.kind,
                "image_tag": d.image_tag,
                "created_at": d.created_at,
            }
            for d in recent
        ],
        "allocated_quota": {
            "note": "quota reserved for ready environments, not measured usage",
            "cpu": sum(int(QUOTAS[e.size]["cpu"]) for e in ready),
            "memory_gi": sum(int(QUOTAS[e.size]["memory"].removesuffix("Gi")) for e in ready),
        },
        "measured_usage": _measured_usage(reader, ready),
        "components": {
            "database": "ok",
            "executor": settings.executor,
            "kubernetes": reader.reachable(),
            "argocd": delivery.reachable(),
            "vault": secrets.reachable(),
            "gitops_repository": "initialised" if (repo.root / ".git").exists() else "empty",
        },
    }


def _measured_usage(reader: KubernetesReader, ready: list[Environment]) -> dict:
    """Sum of what metrics-server reports for the caller's ready environments."""
    if not reader.configured:
        return {"available": False, "reason": "no cluster metrics source is connected"}
    collected = [reader.namespace(e.namespace).get("usage", {}) for e in ready[:50]]
    measured = [u for u in collected if u.get("available")]
    if not measured:
        return {"available": False, "reason": "no pod metrics have been collected yet"}
    return {
        "available": True,
        "environments": len(measured),
        "cpu_millicores": round(sum(u["cpu_millicores"] for u in measured), 1),
        "memory_mib": round(sum(u["memory_mib"] for u in measured), 1),
    }
