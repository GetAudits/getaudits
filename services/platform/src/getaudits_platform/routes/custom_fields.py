"""Custom fields API (feature 002 T15; FR-002-37 to 39; AC-002-19, 20).

A field's type is fixed once created: answers recorded against it (feature 005) keep their
meaning. Renaming changes only what is shown; answers stay linked by id (FR-002-39).
"""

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
    company_scope_sql,
    granting,
    require_action,
)
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import custom_fields as repo
from getaudits_platform.schemas.custom_fields import CustomFieldIn, CustomFieldOut, FieldType

router = APIRouter(tags=["custom fields"])
FEATURE = "feat:custom_fields"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _duplicate(exc: Exception) -> ApiError:
    error = ApiError(
        409,
        "duplicate_field_name",
        "A custom field with this field name already exists",
        {"field": "fieldName"},
    )
    error.__cause__ = exc
    return error


def _out(row: dict[str, Any], associations: list[dict[str, str]] | None = None) -> CustomFieldOut:
    return CustomFieldOut.model_validate(
        {
            **row,
            "label": row["display_name"] or row["field_name"],
            "default_value": repo.shown_default(row["field_type"], row["default_value"]),
            "associations": associations or [],
        }
    )


async def _associations(ctx: RequestContext, rows: list[dict]) -> dict[str, list[dict[str, str]]]:
    """Association names per field, only for callers who may view associations (002 T20)."""
    capsules = granting(ctx.access, "feat:associations", "association:portal:view")
    if not capsules:
        return {}
    return await repo.associations_of(
        ctx.cur, [r["id"] for r in rows], company_scope_sql(capsules, "a_c")
    )


async def _shown(ctx: RequestContext, row: dict) -> CustomFieldOut:
    return _out(row, (await _associations(ctx, [row])).get(row["id"]))


def _fields(body: CustomFieldIn) -> dict[str, Any]:
    return {
        "field_name": body.field_name,
        "display_name": body.display_name,
        "options": body.options,
        "default_value": repo.stored_default(body.field_type, body.default_value),
        "mandatory": body.mandatory,
        "show_in_app": body.show_in_app,
    }


async def _load(ctx: RequestContext, field_id: str, *, lock: bool = False) -> dict:
    try:
        fid = normalize_id(field_id)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Custom field not found") from exc
    row = await repo.get(ctx.cur, fid, lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Custom field not found")
    return row


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    def snap(row: dict) -> dict:
        return _out(row).model_dump(mode="json", by_alias=True)

    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="custom_field",
        entity_id=after["id"],
        before=snap(before) if before else None,
        after=snap(after),
        request_id=ctx.request_id,
    )


@router.get("/custom-fields", response_model=Page[CustomFieldOut], summary="List custom fields")
async def list_custom_fields(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    field_type: Annotated[FieldType | None, Query(alias="fieldType")] = None,
    mandatory: bool | None = None,
    show_in_app: Annotated[bool | None, Query(alias="showInApp")] = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
    association_id: Annotated[
        str | None, Query(alias="associationId", description="Fields this association asks")
    ] = None,
) -> Page[CustomFieldOut]:
    params = PageParams(page=page, size=size)
    if association_id is not None and association_id.strip():
        try:
            association_id = normalize_id(association_id)
        except ValueError as exc:
            raise ApiError(
                422, "invalid_id", "associationId is not a valid id", {"field": "associationId"}
            ) from exc
    else:
        association_id = None
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "custom_field:portal:view")
        rows, total = await repo.page(
            ctx.cur,
            status=status,
            search=search,
            field_type=field_type,
            mandatory=mandatory,
            show_in_app=show_in_app,
            limit=params.size,
            offset=params.offset,
            association_id=association_id,
        )
        named = await _associations(ctx, rows)
    return Page[CustomFieldOut].build([_out(r, named.get(r["id"])) for r in rows], total, params)


@router.post(
    "/custom-fields", response_model=CustomFieldOut, status_code=201, summary="Add a custom field"
)
async def create_custom_field(
    request: Request, claims: ClaimsDep, body: CustomFieldIn, x_company_id: CompanyHeader = None
) -> CustomFieldOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "custom_field:portal:create")
            row = await repo.insert(
                ctx.cur,
                {
                    "id": new_id(),
                    "tenant_id": ctx.tenant_id,
                    "field_type": body.field_type,
                    **_fields(body),
                },
            )
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise _duplicate(exc) from exc
    return _out(row)


@router.put(
    "/custom-fields/{field_id}", response_model=CustomFieldOut, summary="Edit a custom field"
)
async def update_custom_field(
    request: Request,
    claims: ClaimsDep,
    field_id: str,
    body: CustomFieldIn,
    x_company_id: CompanyHeader = None,
) -> CustomFieldOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "custom_field:portal:edit")
            before = await _load(ctx, field_id, lock=True)
            if before["status"] == 2:
                raise ApiError(409, "custom_field_archived", "Restore the field before changing it")
            if body.field_type != before["field_type"]:
                raise ApiError(
                    422,
                    "type_locked",
                    "A field's type cannot change; add a new field instead",
                    {"field": "fieldType"},
                )
            after = await repo.update(ctx.cur, before["id"], _fields(body))
            await _log(ctx, "update", before, after)
            shown = await _shown(ctx, after)
    except psycopg.errors.UniqueViolation as exc:
        raise _duplicate(exc) from exc
    return shown


async def _set_status(request, claims, field_id, x_company_id, status: int) -> CustomFieldOut:
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "custom_field:portal:archive")
        before = await _load(ctx, field_id, lock=True)
        if before["status"] == status:
            return await _shown(ctx, before)
        after = await repo.update(ctx.cur, before["id"], {"status": status})
        await _log(ctx, action, before, after)
        return await _shown(ctx, after)


@router.post(
    "/custom-fields/{field_id}/archive",
    response_model=CustomFieldOut,
    summary="Archive a custom field",
)
async def archive_custom_field(
    request: Request, claims: ClaimsDep, field_id: str, x_company_id: CompanyHeader = None
) -> CustomFieldOut:
    return await _set_status(request, claims, field_id, x_company_id, 2)


@router.post(
    "/custom-fields/{field_id}/restore",
    response_model=CustomFieldOut,
    summary="Restore a custom field",
)
async def restore_custom_field(
    request: Request, claims: ClaimsDep, field_id: str, x_company_id: CompanyHeader = None
) -> CustomFieldOut:
    return await _set_status(request, claims, field_id, x_company_id, 1)
