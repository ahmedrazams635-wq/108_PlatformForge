import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid.uuid4())


class Tier(StrEnum):
    DEV = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class RequestStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    QUEUED = "queued"
    PLANNING = "planning"
    AWAITING_PLAN_REVIEW = "awaiting_plan_review"
    APPLYING = "applying"
    CONFIGURING = "configuring"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


RUNNING = (RequestStatus.PLANNING, RequestStatus.APPLYING, RequestStatus.CONFIGURING)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict: JSON, list: JSON}


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(default=now)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    subject: Mapped[str] = mapped_column(String(200), unique=True)
    username: Mapped[str] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(200))
    roles: Mapped[list] = mapped_column(default=list)
    teams: Mapped[list] = mapped_column(default=list)
    last_seen_at: Mapped[datetime] = mapped_column(default=now)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    team_id: Mapped[str] = mapped_column(ForeignKey("teams.id"), index=True)
    template_id: Mapped[str] = mapped_column(String(60))
    template_version: Mapped[str] = mapped_column(String(20))
    parameters: Mapped[dict] = mapped_column(default=dict)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=now)

    team: Mapped[Team] = relationship(lazy="joined")
    environments: Mapped[list["Environment"]] = relationship(back_populates="application")


class Environment(Base):
    __tablename__ = "environments"
    __table_args__ = (UniqueConstraint("application_id", "tier"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    tier: Mapped[str] = mapped_column(String(20))
    namespace: Mapped[str] = mapped_column(String(63), unique=True)
    size: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="requested")
    execution_mode: Mapped[str | None] = mapped_column(String(20))
    secret_refs: Mapped[list] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(default=now)

    application: Mapped[Application] = relationship(back_populates="environments", lazy="joined")


class ProvisioningRequest(Base):
    __tablename__ = "provisioning_requests"
    __table_args__ = (
        # At most one live request per environment, enforced by PostgreSQL itself.
        Index(
            "uq_one_active_request",
            "environment_id",
            unique=True,
            postgresql_where=text("status NOT IN ('succeeded','failed','rejected','cancelled')"),
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    requested_by: Mapped[str] = mapped_column(String(200))
    justification: Mapped[str] = mapped_column(String(500), default="")
    approved_by: Mapped[str | None] = mapped_column(String(200))
    plan_approved_by: Mapped[str | None] = mapped_column(String(200))
    plan: Mapped[dict | None]
    plan_hash: Mapped[str | None] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)
    not_before: Mapped[datetime] = mapped_column(default=now)
    lease_until: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)

    environment: Mapped[Environment] = relationship(lazy="joined")
    logs: Mapped[list["ProvisioningLog"]] = relationship(order_by="ProvisioningLog.id")


class ProvisioningLog(Base):
    __tablename__ = "provisioning_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("provisioning_requests.id"), index=True)
    ts: Mapped[datetime] = mapped_column(default=now)
    level: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text)


class Deployment(Base):
    __tablename__ = "deployments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    image_tag: Mapped[str] = mapped_column(String(128))
    git_revision: Mapped[str] = mapped_column(String(40))
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(default=now, index=True)
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(60), index=True)
    target: Mapped[str] = mapped_column(String(200))
    team_id: Mapped[str | None] = mapped_column(String(36), index=True)
    details: Mapped[dict] = mapped_column(default=dict)
