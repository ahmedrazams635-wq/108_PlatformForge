from dataclasses import dataclass

from fastapi import Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import NotFound
from app.core.security import Principal, current_user, member_of
from app.models import Application, Environment, ProvisioningRequest
from app.services.gitops import GitOpsRepository
from app.services.integrations import ArgoCD, Vault
from app.services.kubernetes import KubernetesReader


@dataclass
class Paging:
    limit: int = Query(20, ge=1, le=100)
    offset: int = Query(0, ge=0)


def paginate(db: Session, query, paging: Paging, convert=lambda x: x) -> dict:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = db.scalars(query.limit(paging.limit).offset(paging.offset)).unique().all()
    return {
        "items": [convert(i) for i in items],
        "total": total,
        "limit": paging.limit,
        "offset": paging.offset,
    }


def gitops_repo(settings: Settings = Depends(get_settings)) -> GitOpsRepository:
    return GitOpsRepository(settings.gitops_repo_dir, settings.gitops_remote_url)


def argocd(settings: Settings = Depends(get_settings)) -> ArgoCD:
    return ArgoCD(settings)


def kube(settings: Settings = Depends(get_settings)) -> KubernetesReader:
    return KubernetesReader(settings)


def vault(settings: Settings = Depends(get_settings)) -> Vault:
    return Vault(settings)


# Objects belonging to another team answer 404, so their existence is not disclosed.
def get_application(
    app_id: str, db: Session = Depends(get_db), user: Principal = Depends(current_user)
) -> Application:
    app = db.get(Application, app_id)
    if not app or not member_of(user, app.team):
        raise NotFound("application not found")
    return app


def get_environment(
    env_id: str, db: Session = Depends(get_db), user: Principal = Depends(current_user)
) -> Environment:
    env = db.get(Environment, env_id)
    if not env or not member_of(user, env.application.team):
        raise NotFound("environment not found")
    return env


def get_request(
    req_id: str, db: Session = Depends(get_db), user: Principal = Depends(current_user)
) -> ProvisioningRequest:
    req = db.get(ProvisioningRequest, req_id)
    if not req or not member_of(user, req.environment.application.team):
        raise NotFound("provisioning request not found")
    return req
