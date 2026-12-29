"""ORM object to API shape."""

from app.models import Application, Environment, ProvisioningRequest, Tier
from app.schemas import ApplicationOut, EnvironmentOut, RequestDetail, RequestOut


def environment(env: Environment) -> EnvironmentOut:
    return EnvironmentOut(
        id=env.id,
        application=env.application.name,
        team=env.application.team.slug,
        tier=env.tier,
        namespace=env.namespace,
        size=env.size,
        status=env.status,
        execution_mode=env.execution_mode,
        secret_refs=env.secret_refs,
    )


def _promotion_order(env: Environment) -> int:
    return list(Tier).index(Tier(env.tier))


def application(app: Application) -> ApplicationOut:
    return ApplicationOut(
        id=app.id,
        name=app.name,
        description=app.description,
        team=app.team.slug,
        template_id=app.template_id,
        template_version=app.template_version,
        parameters=app.parameters,
        created_at=app.created_at,
        environments=[environment(e) for e in sorted(app.environments, key=_promotion_order)],
    )


def request(req: ProvisioningRequest, detail: bool = False) -> RequestOut:
    data = {
        name: getattr(req, name)
        for name in RequestOut.model_fields
        if name not in ("application", "tier", "namespace")
    }
    data |= {
        "application": req.environment.application.name,
        "tier": req.environment.tier,
        "namespace": req.environment.namespace,
    }
    if detail:
        return RequestDetail(**data, logs=req.logs)
    return RequestOut(**data)
