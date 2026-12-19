"""Associations API (feature 002 T19; FR-002-40 to 43; AC-002-21, 22; plan A19).

An association ties checklists (by id, department or tag) to locations and custom fields,
optionally within one company. Associations add to each other (FR-002-43): nothing here
decides between two associations. Checklists live in the forms service, so their ids,
departments and tags are stored as given (plan A15); the forms service resolves them.
"""

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.entitlement import Capsule
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.pagination import Page, PageParams

from getaudits_platform.access import (
    check_company_header,
    company_location_ids,
    company_scope_sql,
    require_action,
)
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import associations as repo
from getaudits_platform.repo import companies as companies_repo
from getaudits_platform.repo import departments as departments_repo
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.schemas.associations import AppliesTo, AssociationIn, AssociationOut

router = APIRouter(tags=["associations"])
FEATURE = "feat:associations"
DEFAULT_NAME = "Association"
NAME_LIMIT = 200
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _out(row: dict[str, Any]) -> AssociationOut:
    return AssociationOut.model_validate(row)


def _invalid(code: str, message: str, field: str, **details: str) -> ApiError:
    return ApiError(422, code, message, {"field": field, **details})


def _id_or_422(value: str | None, field: str) -> str | None:
    if value is None or not value.strip():
        return None
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise _invalid("invalid_id", f"{field} is not a valid id", field) from exc


def _ids_or_422(values: list[str] | None, field: str) -> list[str]:
    return [i for v in values or [] if (i := _id_or_422(v, field))]


async def _load(ctx: RequestContext, association_id: str, *, lock: bool = False) -> dict:
    try:
        aid = normalize_id(association_id)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Association not found") from exc
    row = await repo.get(ctx.cur, aid, lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Association not found")
    return row


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    def snap(row: dict) -> dict:
        return _out(row).model_dump(mode="json", by_alias=True)

    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="association",
        entity_id=after["id"],
        before=snap(before) if before else None,
        after=snap(after),
        request_id=ctx.request_id,
    )


async def _check_company(ctx: RequestContext, capsules: list[Capsule], company_id: str) -> None:
    company = await companies_repo.get(ctx.cur, company_id)
    if company is None or company["status"] != 1:
        raise _invalid(
            "invalid_company", "Choose an active company", "companyId", companyId=company_id
        )
    locations = tuple(await company_location_ids(ctx.cur, company_id))
    if not any(c.covers_company(company_id, locations) for c in capsules):
        raise ApiError(403, "out_of_scope", "Company is outside your entitlement")


async def _validated(
    ctx: RequestContext, capsules: list[Capsule], body: AssociationIn, keep: dict | None
) -> dict[str, Any]:
    """Check the body against the scope rules (FR-002-41, 42) and return the stored columns.
    `keep` is the row being edited: targets it already has are kept even if archived since."""
    if not (body.checklist_ids or body.checklist_department_ids or body.checklist_tag_ids):
        raise _invalid(
            "checklist_required",
            "Choose at least one checklist, department or checklist tag",
            "checklistIds",
        )
    if body.applies_to in ("locations", "all") and not body.location_ids:
        raise _invalid("locations_required", "Choose at least one location", "locationIds")
    if body.applies_to in ("custom_fields", "all") and not body.custom_field_ids:
        raise _invalid(
            "custom_fields_required", "Choose at least one custom field", "customFieldIds"
        )
    location_ids = body.location_ids if body.applies_to != "custom_fields" else []
    field_ids = body.custom_field_ids if body.applies_to != "locations" else []
    await departments_repo.check_ids(
        ctx.cur, body.checklist_department_ids, keep["checklist_department_ids"] if keep else []
    )
    await tags_repo.check_ids(
        ctx.cur,
        body.checklist_tag_ids,
        keep["checklist_tag_ids"] if keep else [],
        field="checklistTagIds",
    )
    if body.company_id:
        await _check_company(ctx, capsules, body.company_id)
    kept_locations = set(keep["location_ids"]) if keep else set()
    found = await repo.active_locations(ctx.cur, location_ids)
    for lid in location_ids:
        row = found.get(lid)
        fits = row is not None and (row["status"] == 1 or lid in kept_locations)
        if fits and body.company_id and row["company_id"] != body.company_id:
            fits = False
        if not fits:
            raise _invalid(
                "invalid_location",
                "Choose active locations of the chosen company",
                "locationIds",
                locationId=lid,
            )
        if not any(c.covers_location(row["company_id"], lid) for c in capsules):
            raise ApiError(403, "out_of_scope", "Location is outside your entitlement")
    kept_fields = set(keep["custom_field_ids"]) if keep else set()
    fields = await repo.field_rows(ctx.cur, field_ids)
    for fid in field_ids:
        row = fields.get(fid)
        if row is None or (row["status"] != 1 and fid not in kept_fields):
            raise _invalid(
                "invalid_custom_field",
                "Choose active custom fields",
                "customFieldIds",
                customFieldId=fid,
            )
    name = body.name or ", ".join(fields[f]["label"] for f in field_ids) or DEFAULT_NAME
    await repo.lock_names(ctx.cur, ctx.tenant_id)
    name = await repo.free_name(ctx.cur, name[:NAME_LIMIT].strip(), keep["id"] if keep else None)
    return {
        "name": name,
        "applies_to": body.applies_to,
        "checklist_ids": body.checklist_ids,
        "checklist_department_ids": body.checklist_department_ids,
        "checklist_tag_ids": body.checklist_tag_ids,
        "company_id": body.company_id,
        "location_ids": location_ids,
        "custom_field_ids": field_ids,
    }


def _name_taken(exc: Exception) -> ApiError:
    # Only reachable if the name lock was bypassed; the number is chosen under the lock.
    error = ApiError(
        409, "duplicate_name", "An association with this name exists", {"field": "name"}
    )
    error.__cause__ = exc
    return error


@router.get("/associations", response_model=Page[AssociationOut], summary="List associations")
async def list_associations(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    company_id: Annotated[str | None, Query(alias="companyId")] = None,
    location_id: Annotated[str | None, Query(alias="locationId")] = None,
    custom_field_id: Annotated[str | None, Query(alias="customFieldId")] = None,
    applies_to: Annotated[AppliesTo | None, Query(alias="appliesTo")] = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
    checklist_id: Annotated[
        str | None,
        Query(alias="checklistId", description="Associations that reach this checklist"),
    ] = None,
    checklist_department_id: Annotated[
        list[str] | None,
        Query(alias="checklistDepartmentId", description="The checklist's departments"),
    ] = None,
    checklist_tag_id: Annotated[
        list[str] | None, Query(alias="checklistTagId", description="The checklist's tags")
    ] = None,
) -> Page[AssociationOut]:
    params = PageParams(page=page, size=size)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        capsules = require_action(ctx.access, FEATURE, "association:portal:view")
        rows, total = await repo.page(
            ctx.cur,
            company_scope_sql(capsules, "a_c"),
            status=status,
            search=search,
            company_id=_id_or_422(company_id, "companyId"),
            location_id=_id_or_422(location_id, "locationId"),
            custom_field_id=_id_or_422(custom_field_id, "customFieldId"),
            applies_to=applies_to,
            limit=params.size,
            offset=params.offset,
            checklist_id=_id_or_422(checklist_id, "checklistId"),
            checklist_department_ids=_ids_or_422(checklist_department_id, "checklistDepartmentId"),
            checklist_tag_ids=_ids_or_422(checklist_tag_id, "checklistTagId"),
        )
    return Page[AssociationOut].build([_out(r) for r in rows], total, params)


@router.get(
    "/associations/{association_id}", response_model=AssociationOut, summary="Get an association"
)
async def get_association(
    request: Request, claims: ClaimsDep, association_id: str, x_company_id: CompanyHeader = None
) -> AssociationOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "association:portal:view")
        row = await _load(ctx, association_id)
    return _out(row)


@router.post(
    "/associations", response_model=AssociationOut, status_code=201, summary="Add an association"
)
async def create_association(
    request: Request, claims: ClaimsDep, body: AssociationIn, x_company_id: CompanyHeader = None
) -> AssociationOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            capsules = require_action(ctx.access, FEATURE, "association:portal:create")
            fields = await _validated(ctx, capsules, body, None)
            aid = await repo.insert(ctx.cur, {"id": new_id(), "tenant_id": ctx.tenant_id, **fields})
            row = await repo.get(ctx.cur, aid)
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise _name_taken(exc) from exc
    return _out(row)


@router.put(
    "/associations/{association_id}", response_model=AssociationOut, summary="Edit an association"
)
async def update_association(
    request: Request,
    claims: ClaimsDep,
    association_id: str,
    body: AssociationIn,
    x_company_id: CompanyHeader = None,
) -> AssociationOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            capsules = require_action(ctx.access, FEATURE, "association:portal:edit")
            before = await _load(ctx, association_id, lock=True)
            if before["status"] == 2:
                raise ApiError(
                    409, "association_archived", "Restore the association before changing it"
                )
            fields = await _validated(ctx, capsules, body, before)
            await repo.update(ctx.cur, before["id"], fields)
            after = await repo.get(ctx.cur, before["id"])
            await _log(ctx, "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise _name_taken(exc) from exc
    return _out(after)


async def _set_status(request, claims, association_id, x_company_id, status: int):
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "association:portal:archive")
        before = await _load(ctx, association_id, lock=True)
        if before["status"] == status:
            return _out(before)
        await repo.update(ctx.cur, before["id"], {"status": status})
        after = await repo.get(ctx.cur, before["id"])
        await _log(ctx, action, before, after)
    return _out(after)


@router.post(
    "/associations/{association_id}/archive",
    response_model=AssociationOut,
    summary="Archive an association",
)
async def archive_association(
    request: Request, claims: ClaimsDep, association_id: str, x_company_id: CompanyHeader = None
) -> AssociationOut:
    return await _set_status(request, claims, association_id, x_company_id, 2)


@router.post(
    "/associations/{association_id}/restore",
    response_model=AssociationOut,
    summary="Restore an association",
)
async def restore_association(
    request: Request, claims: ClaimsDep, association_id: str, x_company_id: CompanyHeader = None
) -> AssociationOut:
    return await _set_status(request, claims, association_id, x_company_id, 1)
