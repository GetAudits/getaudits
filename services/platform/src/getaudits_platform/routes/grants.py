"""Access grants for module services, their public keys, and name lookups.

Feature 003 T2 (FR-003-40 to 42; plan ADR-005, A2 to A6).
"""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from getaudits_shared.access_grant import (
    GRANT_TTL_SECONDS,
    GrantCapsule,
    GrantClaims,
    Signer,
    issue_grant,
    jwks_of,
)
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from pydantic import Field

from getaudits_platform.context import request_context
from getaudits_platform.features import SERVICE_DIMENSIONS, SERVICE_ROWS
from getaudits_platform.schemas.base import ApiModel

router = APIRouter()

ACTIVE = 1
LOOKUP_KINDS = ("tags", "departments")


class GrantOut(ApiModel):
    grant: str
    expires_at: datetime


class TagLookup(ApiModel):
    id: str
    name: str
    category_id: str
    category_name: str


class NameLookup(ApiModel):
    id: str
    name: str


class LookupsOut(ApiModel):
    tags: list[TagLookup] = Field(default_factory=list)
    departments: list[NameLookup] = Field(default_factory=list)


def _signer(request: Request) -> Signer:
    signer = getattr(request.app.state, "grant_signer", None)
    if signer is None:
        raise ApiError(503, "no_grant_signer", "Access grants are not configured")
    return signer


def _dimension(capsule: Any, name: str, dimensions: tuple[str, ...]) -> list[str]:
    return sorted(getattr(capsule, name)) if name in dimensions else []


def reduce_capsules(views: list[Any], service: str) -> list[GrantCapsule]:
    """Keep only the service's rows and scope dimensions; drop capsules with nothing left."""
    rows = SERVICE_ROWS[service]
    dimensions = SERVICE_DIMENSIONS.get(service, ())
    out = []
    for view in views:
        capsule = view.capsule
        grants = {f: sorted(a) for f, a in capsule.grants.items() if f in rows and a}
        if not grants:
            continue
        out.append(
            GrantCapsule(
                policy_id=capsule.policy_id,
                grants=grants,
                checklist_ids=_dimension(capsule, "checklist_ids", dimensions),
                department_ids=_dimension(capsule, "department_ids", dimensions),
                checklist_tag_ids=_dimension(capsule, "checklist_tag_ids", dimensions),
                entity_ids=_dimension(capsule, "entity_ids", dimensions),
                location_ids=_dimension(capsule, "location_ids", dimensions),
            )
        )
    return out


@router.get(
    "/me/access-grant",
    response_model=GrantOut,
    response_model_by_alias=True,
    summary="A short-lived access grant for one module service (ADR-005)",
)
async def access_grant(
    request: Request,
    claims: Annotated[Claims, Depends(current_claims)],
    service: Annotated[str, Query(max_length=40)],
) -> GrantOut:
    if service not in SERVICE_ROWS:
        raise ApiError(422, "unknown_service", "No module service has that name")
    signer = _signer(request)
    async with request_context(request, claims) as ctx:
        user = ctx.user
        capsules = reduce_capsules(ctx.access.views, service)
    now = int(datetime.now(UTC).timestamp())
    token = issue_grant(
        signer,
        GrantClaims(
            sub=claims.sub,
            tenant_id=claims.tenant_id,
            user_id=user["id"],
            user_name=user["name"],
            licence=user["licence_type"],
            owner=bool(user["is_owner"]),
            service=service,
            capsules=capsules,
        ),
        now=now,
    )
    return GrantOut(grant=token, expires_at=datetime.fromtimestamp(now + GRANT_TTL_SECONDS, UTC))


@router.get(
    "/access-keys.json",
    summary="Public keys that verify access grants (JWKS, no sign-in needed)",
)
def access_keys(request: Request, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    return jwks_of(_signer(request))


@router.get(
    "/lookups",
    response_model=LookupsOut,
    response_model_by_alias=True,
    summary="Names of active tags and departments, for any active user",
)
async def lookups(
    request: Request,
    claims: Annotated[Claims, Depends(current_claims)],
    kinds: Annotated[str, Query(max_length=100)] = "tags,departments",
) -> LookupsOut:
    wanted = [k.strip() for k in kinds.split(",") if k.strip()]
    unknown = [k for k in wanted if k not in LOOKUP_KINDS]
    if unknown or not wanted:
        raise ApiError(422, "unknown_lookup", "Unknown lookup kind", {"kinds": unknown})
    out = LookupsOut()
    async with request_context(request, claims) as ctx:
        if "tags" in wanted:
            await ctx.cur.execute(
                "SELECT t.id, t.name, c.id AS category_id, c.name AS category_name"
                " FROM platform.tags t"
                " JOIN platform.tag_categories c"
                " ON c.tenant_id = t.tenant_id AND c.id = t.category_id"
                " WHERE t.status = %s AND c.status = %s ORDER BY c.name, t.name",
                (ACTIVE, ACTIVE),
            )
            out.tags = [TagLookup(**row) for row in await ctx.cur.fetchall()]
        if "departments" in wanted:
            await ctx.cur.execute(
                "SELECT id, name FROM platform.departments WHERE status = %s ORDER BY name",
                (ACTIVE,),
            )
            out.departments = [NameLookup(**row) for row in await ctx.cur.fetchall()]
    return out
