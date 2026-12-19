"""Departments API (feature 002 T14; FR-002-30 to 32; AC-002-16; plan A2).

Departments are tenant-wide. Checklists join them in group 3, once feature 003 exists (A15).
"""

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.pagination import Page, PageParams

from getaudits_platform.access import check_company_header, require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import departments as repo
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.schemas.departments import ICONS, DepartmentIn, DepartmentOut

router = APIRouter(tags=["departments"])
FEATURE = "feat:departments"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]
DUPLICATE = "A department with this name already exists"


def _out(row: dict[str, Any]) -> DepartmentOut:
    return DepartmentOut.model_validate(row)


async def _load(ctx: RequestContext, dept_id: str, *, lock: bool = False) -> dict:
    try:
        did = normalize_id(dept_id)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Department not found") from exc
    row = await repo.get(ctx.cur, did, lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Department not found")
    return row


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    def snap(row: dict) -> dict:
        return _out(row).model_dump(mode="json", by_alias=True)

    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="department",
        entity_id=after["id"],
        before=snap(before) if before else None,
        after=snap(after),
        request_id=ctx.request_id,
    )


@router.get("/departments/icons", response_model=list[str], summary="Built-in department icons")
async def department_icons(request: Request, claims: ClaimsDep) -> list[str]:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "department:portal:view")
    return list(ICONS)


@router.get("/departments", response_model=Page[DepartmentOut], summary="List departments")
async def list_departments(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    tag: str | None = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
) -> Page[DepartmentOut]:
    params = PageParams(page=page, size=size)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "department:portal:view")
        rows, total = await repo.page(
            ctx.cur,
            status=status,
            search=search,
            tag=tag,
            limit=params.size,
            offset=params.offset,
        )
    return Page[DepartmentOut].build([_out(r) for r in rows], total, params)


@router.post(
    "/departments", response_model=DepartmentOut, status_code=201, summary="Create a department"
)
async def create_department(
    request: Request, claims: ClaimsDep, body: DepartmentIn, x_company_id: CompanyHeader = None
) -> DepartmentOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "department:portal:create")
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags)
            row = await repo.insert(
                ctx.cur,
                {
                    "id": new_id(),
                    "tenant_id": ctx.tenant_id,
                    "name": body.name,
                    "icon": body.icon,
                    "tags": list(dict.fromkeys(body.tags)),
                },
            )
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    return _out(row)


@router.put(
    "/departments/{department_id}", response_model=DepartmentOut, summary="Edit a department"
)
async def update_department(
    request: Request,
    claims: ClaimsDep,
    department_id: str,
    body: DepartmentIn,
    x_company_id: CompanyHeader = None,
) -> DepartmentOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "department:portal:edit")
            before = await _load(ctx, department_id, lock=True)
            if before["status"] == 2:
                raise ApiError(
                    409, "department_archived", "Restore the department before changing it"
                )
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags, before["tags"])
            after = await repo.update(
                ctx.cur,
                before["id"],
                {"name": body.name, "icon": body.icon, "tags": list(dict.fromkeys(body.tags))},
            )
            await _log(ctx, "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    return _out(after)


async def _set_status(request, claims, department_id, x_company_id, status: int):
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "department:portal:archive")
        before = await _load(ctx, department_id, lock=True)
        if before["status"] == status:
            return _out(before)
        after = await repo.update(ctx.cur, before["id"], {"status": status})
        await _log(ctx, action, before, after)
    return _out(after)


@router.post(
    "/departments/{department_id}/archive",
    response_model=DepartmentOut,
    summary="Archive a department",
)
async def archive_department(
    request: Request, claims: ClaimsDep, department_id: str, x_company_id: CompanyHeader = None
) -> DepartmentOut:
    """Stays visible in history and analytics; takes no new tags or selections (AC-002-16)."""
    return await _set_status(request, claims, department_id, x_company_id, 2)


@router.post(
    "/departments/{department_id}/restore",
    response_model=DepartmentOut,
    summary="Restore a department",
)
async def restore_department(
    request: Request, claims: ClaimsDep, department_id: str, x_company_id: CompanyHeader = None
) -> DepartmentOut:
    return await _set_status(request, claims, department_id, x_company_id, 1)
