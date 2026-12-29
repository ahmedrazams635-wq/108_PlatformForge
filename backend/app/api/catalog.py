"""Identity, teams, templates and the application catalog."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import views
from app.api.deps import Paging, get_application, paginate
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import Conflict, NotFound
from app.core.security import (
    Principal,
    current_user,
    require_admin,
    require_member,
    visible_team_ids,
)
from app.models import Application, Team, User
from app.schemas import (
    ApplicationIn,
    ApplicationOut,
    Page,
    TeamIn,
    TeamOut,
    TemplateOut,
    UserOut,
)
from app.services import audit, templates

router = APIRouter()


@router.get("/me", tags=["identity"])
def me(user: Principal = Depends(current_user)) -> dict:
    return {
        "username": user.username,
        "email": user.email,
        "roles": sorted(user.roles),
        "teams": sorted(user.teams),
    }


@router.get("/users", response_model=Page[UserOut], tags=["identity"])
def users(
    paging: Paging = Depends(), db: Session = Depends(get_db), _: Principal = Depends(require_admin)
):
    return paginate(db, select(User).order_by(User.username), paging)


@router.get("/teams", response_model=Page[TeamOut], tags=["identity"])
def teams(
    paging: Paging = Depends(), db: Session = Depends(get_db), _: Principal = Depends(current_user)
):
    return paginate(db, select(Team).order_by(Team.slug), paging)


@router.post("/teams", response_model=TeamOut, status_code=201, tags=["identity"])
def create_team(
    body: TeamIn, db: Session = Depends(get_db), user: Principal = Depends(require_admin)
):
    team = Team(slug=body.slug, name=body.name)
    db.add(team)
    try:
        db.flush()
    except IntegrityError as exc:
        raise Conflict("a team with that slug already exists") from exc
    audit.record(db, user.subject, "team.created", team.slug, team.id)
    db.commit()
    return team


@router.get("/templates", response_model=list[TemplateOut], tags=["templates"])
def list_templates(
    settings: Settings = Depends(get_settings), _: Principal = Depends(current_user)
):
    return list(templates.load_templates(settings.templates_dir).values())


@router.get("/applications", response_model=Page[ApplicationOut], tags=["applications"])
def applications(
    team: str | None = None,
    q: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
    user: Principal = Depends(current_user),
):
    query = select(Application).join(Team).order_by(Application.name)
    allowed = visible_team_ids(db, user)
    if allowed is not None:
        query = query.where(Application.team_id.in_(allowed))
    if team:
        query = query.where(Team.slug == team)
    if q:
        query = query.where(Application.name.contains(q, autoescape=True))
    return paginate(db, query, paging, views.application)


@router.post("/applications", response_model=ApplicationOut, status_code=201, tags=["applications"])
def create_application(
    body: ApplicationIn,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: Principal = Depends(current_user),
):
    team = db.scalar(select(Team).where(Team.slug == body.team))
    if not team:
        raise NotFound(f"team '{body.team}' does not exist")
    require_member(user, team)
    template = templates.get_template(settings.templates_dir, body.template_id)
    templates.validate_name(body.name)
    parameters = templates.validate_parameters(template, body.parameters)
    app = Application(
        name=body.name,
        description=body.description,
        team=team,
        template_id=template.id,
        template_version=template.version,
        parameters=parameters,
        created_by=user.subject,
    )
    db.add(app)
    try:
        db.flush()  # reserves the unique name before anything touches the filesystem
    except IntegrityError as exc:
        raise Conflict("an application with that name already exists") from exc
    destination = settings.workspace_dir / body.name
    if destination.exists():
        raise Conflict("a workspace directory with that name already exists")
    values = {
        **parameters,
        "name": body.name,
        "owner": team.slug,
        "port": template.port,
        "description": body.description or f"{body.name} service",
    }
    # Description is free text that lands in YAML and Markdown, so keep it to safe characters.
    values["description"] = "".join(
        c for c in values["description"] if c.isalnum() or c in " .,-_/()"
    )
    templates.render(template, values, destination, settings.chart_dir)
    audit.record(
        db,
        user.subject,
        "application.created",
        app.name,
        team.id,
        template=template.id,
        version=template.version,
    )
    db.commit()
    response.headers["Location"] = f"/api/v1/applications/{app.id}"
    return views.application(app)


@router.get("/applications/{app_id}", response_model=ApplicationOut, tags=["applications"])
def application(app: Application = Depends(get_application)):
    return views.application(app)
