"""Locations API (FR-001-10, 11, 15; AC-001-08, 09)."""

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.pagination import Page, PageParams

from getaudits_platform.access import (
    check_company_header,
    location_scope_sql,
    require_action,
    require_location,
)
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import locations as repo
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.repo.codes import next_code
from getaudits_platform.schemas.locations import LocationIn, LocationOut

router = APIRouter(tags=["locations"])
FEATURE = "feat:locations"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _out(row: dict[str, Any]) -> LocationOut:
    return LocationOut.model_validate(row)


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True)


def _id_or_404(value: str) -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Location not found") from exc


def _id_or_422(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(
            422, "validation_error", f"{field} is not a valid id", [{"loc": ["body", field]}]
        ) from exc


async def _load_for(ctx: RequestContext, location_id: str, action: str, *, lock: bool = False):
    row = await repo.get(ctx.cur, _id_or_404(location_id), for_update=lock)
    if row is None:
        raise ApiError(404, "not_found", "Location not found")
    require_location(ctx.access, FEATURE, action, row["company_id"], row["id"])
    return row


async def _check_refs(ctx: RequestContext, body: LocationIn) -> tuple[str, str | None]:
    """The company must exist and be active; the hierarchy node must exist in the tenant."""
    company_id = _id_or_422(body.company_id, "companyId") or ""
    status = await repo.company_status(ctx.cur, company_id)
    if status is None:
        raise ApiError(422, "unknown_company", "Company does not exist")
    if status != 1:
        raise ApiError(422, "company_archived", "Company is archived")
    node_id = _id_or_422(body.hierarchy_node_id, "hierarchyNodeId")
    if node_id is not None and not await repo.node_exists(ctx.cur, node_id):
        raise ApiError(422, "unknown_hierarchy_node", "Hierarchy node does not exist")
    return company_id, node_id


def _fields(body: LocationIn, company_id: str, node_id: str | None) -> dict[str, Any]:
    return {
        "company_id": company_id,
        "name": body.name,
        "tags": body.tags,
        "street": body.street,
        "city": body.city,
        "state": body.state,
        "postcode": body.postcode,
        "country": body.country,
        "latitude": body.latitude,
        "longitude": body.longitude,
        "time_zone": body.time_zone,
        "hierarchy_node_id": node_id,
    }


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="location",
        entity_id=after["id"],
        before=_snapshot(before) if before else None,
        after=_snapshot(after),
        request_id=ctx.request_id,
    )


DUPLICATE = "A location with this code already exists"


@router.get("/locations", response_model=Page[LocationOut], summary="List locations")
async def list_locations(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    search: str | None = None,
    name: str | None = None,
    company_id: str | None = None,
    code: str | None = None,
    tags: Annotated[list[str] | None, Query()] = None,
    address: str | None = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
) -> Page[LocationOut]:
    params = PageParams(page=page, size=size)
    async with request_context(request, claims) as ctx:
        header_company = await check_company_header(ctx.cur, ctx.access, x_company_id)
        capsules = require_action(ctx.access, FEATURE, "location:portal:view")
        wanted = _id_or_422(company_id, "company_id") if company_id else None
        if header_company and wanted and wanted != header_company:
            rows, total = [], 0  # the header narrows: another company gives an empty page
        else:
            rows, total = await repo.page(
                ctx.cur,
                location_scope_sql(capsules),
                status=status,
                company_id=header_company or wanted,
                search=search,
                name=name,
                code=code,
                tags=tags,
                address=address,
                limit=params.size,
                offset=params.offset,
            )
    return Page[LocationOut].build([_out(r) for r in rows], total, params)


@router.post("/locations", response_model=LocationOut, status_code=201, summary="Create a location")
async def create_location(
    request: Request, claims: ClaimsDep, body: LocationIn, x_company_id: CompanyHeader = None
) -> LocationOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            company_id, node_id = await _check_refs(ctx, body)
            location_id = new_id()
            # A capsule limited to listed locations cannot cover a new one, so only a capsule
            # with no location limit that covers the company allows the create.
            require_location(ctx.access, FEATURE, "location:portal:create", company_id, location_id)
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags)
            code = body.code or await next_code(ctx.cur, ctx.tenant_id, "location", "locations")
            row = await repo.insert(
                ctx.cur,
                {
                    "id": location_id,
                    "tenant_id": ctx.tenant_id,
                    "code": code,
                    **_fields(body, company_id, node_id),
                },
            )
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", DUPLICATE) from exc
    return _out(row)


@router.get("/locations/{location_id}", response_model=LocationOut, summary="Get a location")
async def get_location(
    request: Request, claims: ClaimsDep, location_id: str, x_company_id: CompanyHeader = None
) -> LocationOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        row = await _load_for(ctx, location_id, "location:portal:view")
    return _out(row)


@router.put("/locations/{location_id}", response_model=LocationOut, summary="Update a location")
async def update_location(
    request: Request,
    claims: ClaimsDep,
    location_id: str,
    body: LocationIn,
    x_company_id: CompanyHeader = None,
) -> LocationOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            before = await _load_for(ctx, location_id, "location:portal:edit", lock=True)
            company_id, node_id = await _check_refs(ctx, body)
            if company_id != before["company_id"]:
                require_location(
                    ctx.access, FEATURE, "location:portal:edit", company_id, before["id"]
                )
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags, before["tags"])
            fields = _fields(body, company_id, node_id)
            if body.code:
                fields["code"] = body.code
            after = await repo.update(ctx.cur, before["id"], fields)
            await _log(ctx, "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", DUPLICATE) from exc
    return _out(after)


@router.post(
    "/locations/{location_id}/archive", response_model=LocationOut, summary="Archive a location"
)
async def archive_location(
    request: Request, claims: ClaimsDep, location_id: str, x_company_id: CompanyHeader = None
) -> LocationOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        before = await _load_for(ctx, location_id, "location:portal:archive", lock=True)
        if before["status"] == 2:
            return _out(before)  # already archived: nothing changes, nothing to log
        after = await repo.update(ctx.cur, before["id"], {"status": 2})
        await _log(ctx, "archive", before, after)
    return _out(after)
