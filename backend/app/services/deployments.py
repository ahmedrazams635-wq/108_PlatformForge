"""Deploy, promote and roll back. Each is a Git commit to the desired-state repository."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Invalid, NotFound
from app.core.security import Principal, require_lead, require_member
from app.models import Deployment, Environment, Tier
from app.services import audit
from app.services.gitops import TAG_PATTERN, GitOpsRepository, desired_state
from app.services.templates import Template

PROMOTION_SOURCE = {Tier.STAGING: Tier.DEV, Tier.PRODUCTION: Tier.STAGING}


def _authorize(user: Principal, env: Environment) -> None:
    team = env.application.team
    (require_lead if env.tier == Tier.PRODUCTION else require_member)(user, team)
    if env.status != "ready":
        raise Conflict("the environment is not ready for deployments")


def _commit(
    db: Session,
    user: Principal,
    env: Environment,
    repo: GitOpsRepository,
    template: Template,
    tag: str,
    kind: str,
    registry: str,
) -> Deployment:
    app = env.application
    state = desired_state(
        app.name,
        app.team.slug,
        env.tier,
        env.size,
        template.port,
        env.namespace,
        tag,
        env.secret_refs,
        registry,
    )
    # Approved template parameters that the running service reads.
    if level := app.parameters.get("log_level"):
        state["config"]["LOG_LEVEL"] = level
    revision = repo.write(
        app.name, env.tier, state, f"{kind}: {app.name} {env.tier} -> {tag} (by {user.username})"
    )
    # Repeating an action that changes nothing returns the record it already produced.
    latest = db.scalar(
        select(Deployment)
        .where(Deployment.environment_id == env.id)
        .order_by(Deployment.created_at.desc())
        .limit(1)
    )
    if latest and latest.git_revision == revision:
        return latest
    item = Deployment(
        environment_id=env.id,
        kind=kind,
        image_tag=tag,
        git_revision=revision,
        created_by=user.subject,
    )
    db.add(item)
    audit.record(
        db,
        user.subject,
        f"deployment.{kind}",
        env.namespace,
        app.team_id,
        image_tag=tag,
        revision=revision,
    )
    db.commit()
    return item


def deploy(db, user, env: Environment, repo, template, tag: str, registry: str) -> Deployment:
    _authorize(user, env)
    if env.tier != Tier.DEV:
        raise Conflict("images reach staging and production by promotion, not direct deploy")
    if not TAG_PATTERN.match(tag) or tag == "latest":
        raise Invalid("use an immutable image tag (not 'latest')")
    return _commit(db, user, env, repo, template, tag, "deploy", registry)


def promote(db, user, env: Environment, repo, template, registry: str) -> Deployment:
    """Copy the image running in the previous tier into this one."""
    _authorize(user, env)
    source = PROMOTION_SOURCE.get(Tier(env.tier))
    if not source:
        raise Conflict("development is deployed directly, not promoted into")
    tag = repo.read(env.application.name, source)["image"]["tag"]
    return _commit(db, user, env, repo, template, tag, "promote", registry)


def rollback(
    db: Session, user, env: Environment, repo, template, deployment_id: str, registry: str
) -> Deployment:
    _authorize(user, env)
    target = db.scalar(
        select(Deployment).where(
            Deployment.id == deployment_id, Deployment.environment_id == env.id
        )
    )
    if not target:
        raise NotFound("that deployment does not belong to this environment")
    # Restore the image that ran then; current size and secret policy still apply.
    return _commit(db, user, env, repo, template, target.image_tag, "rollback", registry)
