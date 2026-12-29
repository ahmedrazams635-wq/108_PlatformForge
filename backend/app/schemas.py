from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import Tier

Size = Literal["small", "medium", "large"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TeamIn(Strict):
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    name: str = Field(min_length=2, max_length=100)


class TeamOut(Out):
    id: str
    slug: str
    name: str


class UserOut(Out):
    username: str
    email: str | None
    roles: list[str]
    teams: list[str]
    last_seen_at: datetime


class TemplateOut(Out):
    id: str
    title: str
    description: str
    version: str
    parameters: dict


class ApplicationIn(Strict):
    name: str
    team: str
    template_id: str
    description: str = Field(default="", max_length=300)
    parameters: dict = Field(default_factory=dict)


class EnvironmentOut(Out):
    id: str
    application: str
    team: str
    tier: Tier
    namespace: str
    size: str
    status: str
    execution_mode: str | None
    secret_refs: list[str]


class ApplicationOut(Out):
    id: str
    name: str
    description: str
    team: str
    template_id: str
    template_version: str
    parameters: dict
    created_at: datetime
    environments: list[EnvironmentOut]


class EnvironmentIn(Strict):
    tier: Tier
    size: Size = "small"
    justification: str = Field(default="", max_length=500)


class DecisionIn(Strict):
    approve: bool
    reason: str = Field(default="", max_length=300)
    plan_hash: str | None = None


class LogOut(Out):
    ts: datetime
    level: str
    message: str


class RequestOut(Out):
    id: str
    application: str
    tier: Tier
    namespace: str
    status: str
    requested_by: str
    justification: str
    approved_by: str | None
    plan_approved_by: str | None
    plan: dict | None
    plan_hash: str | None
    attempts: int
    error: str | None
    created_at: datetime
    updated_at: datetime


class RequestDetail(RequestOut):
    logs: list[LogOut]


class DeployIn(Strict):
    image_tag: str = Field(max_length=128)


class RollbackIn(Strict):
    deployment_id: str


class DeploymentOut(Out):
    id: str
    kind: str
    image_tag: str
    git_revision: str
    created_by: str
    created_at: datetime


class SecretRefIn(Strict):
    name: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,63}$")


class AuditOut(Out):
    ts: datetime
    actor: str
    actor_name: str | None = None
    action: str
    target: str
    details: dict
