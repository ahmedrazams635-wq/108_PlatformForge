"""OIDC bearer-token verification and role/team authorization."""

from dataclasses import dataclass
from functools import lru_cache

import httpx
import jwt
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import Forbidden, Unauthorized, Unavailable
from app.models import Team, User, new_id, now

DEVELOPER = "developer"
TEAM_LEAD = "team-lead"
ADMIN = "platform-admin"
ROLES = {DEVELOPER, TEAM_LEAD, ADMIN}


@dataclass(frozen=True)
class Principal:
    subject: str
    username: str
    email: str | None
    roles: frozenset[str]
    teams: frozenset[str]  # team slugs, from the OIDC "groups" claim

    @property
    def is_admin(self) -> bool:
        return ADMIN in self.roles


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, timeout=5)


def signing_key(token: str, settings: Settings):
    url = settings.oidc_jwks_url
    if not url:
        discovery = settings.oidc_issuer.rstrip("/") + "/.well-known/openid-configuration"
        url = httpx.get(discovery, timeout=5).raise_for_status().json()["jwks_uri"]
    return _jwks_client(url).get_signing_key_from_jwt(token).key


def decode_token(token: str, settings: Settings) -> Principal:
    try:
        key = signing_key(token, settings)
    except (httpx.HTTPError, jwt.PyJWKClientConnectionError) as exc:
        raise Unavailable("identity provider is unreachable") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("invalid token") from exc
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],  # never taken from the token header
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer,
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise Unauthorized("invalid token") from exc
    roles = frozenset(claims.get("realm_access", {}).get("roles", [])) & ROLES
    teams = frozenset(g.strip("/") for g in claims.get("groups", []))
    return Principal(
        subject=claims["sub"],
        username=claims.get("preferred_username", claims["sub"]),
        email=claims.get("email"),
        roles=roles,
        teams=teams,
    )


def current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Principal:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthorized("a bearer token is required")
    user = decode_token(token, settings)
    if not user.roles:
        raise Forbidden("your account has no platform role")
    # Mirror the identity for directory views. Keycloak stays the source of truth.
    values = dict(
        username=user.username,
        email=user.email,
        roles=sorted(user.roles),
        teams=sorted(user.teams),
        last_seen_at=now(),
    )
    db.execute(
        insert(User)
        .values(id=new_id(), subject=user.subject, **values)
        .on_conflict_do_update(index_elements=[User.subject], set_=values)
    )
    db.commit()
    return user


def require_admin(user: Principal = Depends(current_user)) -> Principal:
    if not user.is_admin:
        raise Forbidden("platform administrator role required")
    return user


def member_of(user: Principal, team: Team) -> bool:
    return user.is_admin or team.slug in user.teams


def require_member(user: Principal, team: Team) -> None:
    if not member_of(user, team):
        raise Forbidden("you do not belong to the owning team")


def require_lead(user: Principal, team: Team) -> None:
    if not (user.is_admin or (TEAM_LEAD in user.roles and team.slug in user.teams)):
        raise Forbidden("team lead of the owning team (or platform admin) required")


def visible_team_ids(db: Session, user: Principal) -> list[str] | None:
    """None means unrestricted (administrators)."""
    if user.is_admin:
        return None
    return list(db.scalars(select(Team.id).where(Team.slug.in_(user.teams))))
