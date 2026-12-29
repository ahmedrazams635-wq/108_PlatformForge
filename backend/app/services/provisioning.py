"""Provisioning state machine, approvals and job processing."""

import logging
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Conflict, Forbidden, Invalid
from app.core.security import Principal, require_lead, require_member
from app.models import (
    RUNNING,
    Application,
    Environment,
    ProvisioningLog,
    ProvisioningRequest,
    Tier,
    now,
)
from app.models import RequestStatus as S
from app.services import audit
from app.services.executors import (
    PermanentError,
    Spec,
    TransientError,
    check_policy,
    plan_digest,
)

log = logging.getLogger("platformforge.provisioning")

TRANSITIONS: dict[S, set[S]] = {
    S.PENDING_APPROVAL: {S.QUEUED, S.REJECTED, S.CANCELLED},
    S.QUEUED: {S.PLANNING, S.APPLYING, S.CANCELLED},
    S.PLANNING: {S.AWAITING_PLAN_REVIEW, S.APPLYING, S.QUEUED, S.FAILED},
    S.AWAITING_PLAN_REVIEW: {S.QUEUED, S.REJECTED, S.CANCELLED},
    S.APPLYING: {S.CONFIGURING, S.QUEUED, S.FAILED},
    S.CONFIGURING: {S.SUCCEEDED, S.QUEUED, S.FAILED},
    S.FAILED: {S.QUEUED},
}
SHORT = {Tier.DEV: "dev", Tier.STAGING: "stg", Tier.PRODUCTION: "prod"}


def add_log(db: Session, req: ProvisioningRequest, message: str, level: str = "info") -> None:
    db.add(ProvisioningLog(request_id=req.id, level=level, message=message))


def transition(db: Session, req: ProvisioningRequest, to: S, note: str = "") -> None:
    current = S(req.status)
    if to not in TRANSITIONS.get(current, set()):
        raise Conflict(f"cannot move a request from {current} to {to}")
    req.status = to
    add_log(db, req, f"{current} -> {to}" + (f": {note}" if note else ""))


def request_environment(
    db: Session, user: Principal, app: Application, tier: Tier, size: str, justification: str
) -> ProvisioningRequest:
    require_member(user, app.team)
    if tier == Tier.PRODUCTION:
        if len(justification.strip()) < 10:
            raise Invalid("production requests need a justification of at least 10 characters")
        staging = next((e for e in app.environments if e.tier == Tier.STAGING), None)
        if not staging or staging.status != "ready":
            raise Conflict("a ready staging environment is required before production")
    if size == "large" and tier == Tier.DEV:
        raise Invalid("development environments are limited to small or medium")

    env = next((e for e in app.environments if e.tier == tier), None)
    if env and env.status in ("ready", "provisioning"):
        raise Conflict(f"the {tier} environment already exists or is being provisioned")
    if env is None:
        env = Environment(
            application=app, tier=tier, size=size, namespace=f"{app.name}-{SHORT[tier]}"
        )
        db.add(env)
    env.size = size
    env.status = "requested"
    status = S.QUEUED if tier == Tier.DEV else S.PENDING_APPROVAL
    try:
        db.flush()
        req = ProvisioningRequest(
            environment=env, status=status, requested_by=user.subject, justification=justification
        )
        db.add(req)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("an active request already exists for this environment") from exc
    add_log(db, req, f"requested by {user.username} ({status})")
    audit.record(
        db, user.subject, "provisioning.requested", env.namespace, app.team_id, tier=tier, size=size
    )
    db.commit()
    return req


def _not_own_request(user: Principal, req: ProvisioningRequest) -> None:
    if user.subject == req.requested_by:
        raise Forbidden("you cannot approve your own request")


def decide(
    db: Session,
    user: Principal,
    req: ProvisioningRequest,
    approve: bool,
    reason: str = "",
    plan_hash: str | None = None,
) -> ProvisioningRequest:
    team = req.environment.application.team
    if req.status == S.PENDING_APPROVAL:
        require_lead(user, team)
        _not_own_request(user, req)
        if approve:
            req.approved_by = user.subject
            transition(db, req, S.QUEUED, f"approved by {user.username}")
    elif req.status == S.AWAITING_PLAN_REVIEW:
        if not user.is_admin:
            raise Forbidden("production plans are reviewed by a platform administrator")
        _not_own_request(user, req)
        if approve:
            if plan_hash != req.plan_hash:
                raise Conflict("plan_hash does not match the plan that is awaiting review")
            req.plan_approved_by = user.subject
            req.attempts = 0
            transition(db, req, S.QUEUED, f"plan approved by {user.username}")
    else:
        raise Conflict("this request is not waiting for a decision")
    if not approve:
        transition(db, req, S.REJECTED, reason or f"rejected by {user.username}")
        req.environment.status = "rejected"
    req.not_before = now()
    audit.record(
        db,
        user.subject,
        "provisioning." + ("approved" if approve else "rejected"),
        req.environment.namespace,
        team.id,
        request_id=req.id,
        reason=reason,
    )
    db.commit()
    return req


def cancel(db: Session, user: Principal, req: ProvisioningRequest) -> ProvisioningRequest:
    team = req.environment.application.team
    if user.subject != req.requested_by:
        require_lead(user, team)
    transition(db, req, S.CANCELLED, f"cancelled by {user.username}")
    req.environment.status = "cancelled"
    audit.record(db, user.subject, "provisioning.cancelled", req.environment.namespace, team.id)
    db.commit()
    return req


def retry(db: Session, user: Principal, req: ProvisioningRequest) -> ProvisioningRequest:
    team = req.environment.application.team
    require_member(user, team)
    if req.status != S.FAILED:
        raise Conflict("only failed requests can be retried")
    other = db.scalar(
        select(ProvisioningRequest.id).where(
            ProvisioningRequest.environment_id == req.environment_id,
            ProvisioningRequest.created_at > req.created_at,
        )
    )
    if other:
        raise Conflict("a newer request exists for this environment")
    # A retry re-plans from scratch, so production plan approval must be given again.
    req.plan = req.plan_hash = req.plan_approved_by = None
    req.attempts, req.error, req.not_before = 0, None, now()
    transition(db, req, S.QUEUED, f"manual retry by {user.username}")
    req.environment.status = "requested"
    audit.record(db, user.subject, "provisioning.retried", req.environment.namespace, team.id)
    db.commit()
    return req


def claim_next(db: Session, settings: Settings) -> ProvisioningRequest | None:
    """Take one job. SKIP LOCKED lets several workers run without double execution, and
    an expired lease lets another worker recover a job whose worker died."""
    moment = now()
    req = db.scalars(
        select(ProvisioningRequest)
        .where(
            or_(
                (ProvisioningRequest.status == S.QUEUED)
                & (ProvisioningRequest.not_before <= moment),
                ProvisioningRequest.status.in_(RUNNING)
                & (ProvisioningRequest.lease_until < moment),
            )
        )
        .order_by(ProvisioningRequest.created_at)
        .limit(1)
        .with_for_update(skip_locked=True, of=ProvisioningRequest)
    ).first()
    if not req:
        return None
    if req.status in RUNNING:
        add_log(db, req, "previous worker lease expired; recovering", "warning")
        req.status = S.QUEUED
    if req.attempts >= settings.max_attempts:
        transition(db, req, S.PLANNING)
        transition(db, req, S.FAILED, "attempt limit reached")
        req.environment.status = "failed"
        db.commit()
        return None
    req.attempts += 1
    req.lease_until = moment + timedelta(seconds=settings.lease_seconds)
    transition(
        db, req, S.APPLYING if req.plan_approved_by else S.PLANNING, f"attempt {req.attempts}"
    )
    req.environment.status = "provisioning"
    db.commit()
    return req


def execute(
    db: Session, req: ProvisioningRequest, executor, settings: Settings, vault=None
) -> None:
    env = req.environment
    app = env.application
    spec = Spec(
        app=app.name,
        team=app.team.slug,
        environment=env.tier,
        namespace=env.namespace,
        size=env.size,
    )
    try:
        if req.status == S.PLANNING:
            req.plan = executor.plan(spec)
            req.plan_hash = plan_digest(req.plan)
            add_log(db, req, f"plan: {len(req.plan['changes'])} change(s) [{executor.mode}]")
            check_policy(req.plan)
            add_log(db, req, "policy check passed")
            if env.tier == Tier.PRODUCTION:
                transition(db, req, S.AWAITING_PLAN_REVIEW, "waiting for plan review")
                env.status = "requested"
                req.lease_until = None
                db.commit()
                return
            transition(db, req, S.APPLYING)
            db.commit()
        else:
            if plan_digest(req.plan) != req.plan_hash:
                raise PermanentError("stored plan does not match its reviewed hash")
            check_policy(req.plan)
        add_log(db, req, executor.apply(spec, req.plan))
        transition(db, req, S.CONFIGURING)
        db.commit()
        add_log(db, req, executor.configure(spec))
        if vault and vault.configured and executor.mode != "dry-run":
            vault.ensure_access(app.name, env.tier, env.namespace)
            add_log(db, req, "Vault policy and role configured")
        else:
            add_log(db, req, "Vault step skipped (not configured or dry run)")
        transition(db, req, S.SUCCEEDED)
        env.status = "ready"
        env.execution_mode = executor.mode
        req.error = req.lease_until = None
        audit.record(
            db,
            "system:worker",
            "provisioning.succeeded",
            env.namespace,
            app.team_id,
            mode=executor.mode,
            request_id=req.id,
        )
    except Exception as exc:  # every failure must leave a terminal or retryable state
        log.exception("provisioning %s failed", req.id)
        permanent = isinstance(exc, PermanentError)
        message = (
            str(exc)
            if isinstance(exc, PermanentError | TransientError)
            else (f"unexpected {type(exc).__name__}")
        )
        req.error, req.lease_until = message[:2000], None
        add_log(db, req, message[:2000], "error")
        if not permanent and req.attempts < settings.max_attempts:
            delay = settings.retry_backoff_seconds * 2 ** (req.attempts - 1)
            req.not_before = now() + timedelta(seconds=delay)
            # An approved apply is re-planned; a changed world needs a fresh review.
            req.plan_approved_by = None
            transition(db, req, S.QUEUED, f"retrying in {delay}s")
            env.status = "requested"
        else:
            transition(db, req, S.FAILED)
            env.status = "failed"
            audit.record(
                db,
                "system:worker",
                "provisioning.failed",
                env.namespace,
                app.team_id,
                request_id=req.id,
            )
    db.commit()


def run_once(db: Session, executor, settings: Settings, vault=None) -> bool:
    req = claim_next(db, settings)
    if not req:
        return False
    execute(db, req, executor, settings, vault)
    return True
