"""Companies API (FR-001-10, 11, 15; AC-001-09)."""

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
    company_location_ids,
    company_scope_sql,
    require_action,
    require_company,
)
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import companies as repo
from getaudits_platform.repo.codes import next_code
from getaudits_platform.schemas.companies import CompanyIn, CompanyOut

router = APIRouter(tags=["companies"])
FEATURE = "feat:companies"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _out(row: dict[str, Any]) -> CompanyOut:
    return CompanyOut.model_validate(row)


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True)


def _path_id(value: str) -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Company not found") from exc


async def _load_for(ctx: RequestContext, company_id: str, action: str, *, lock: bool = False):
    row = await repo.get(ctx.cur, _path_id(company_id), for_update=lock)
    if row is None:
        raise ApiError(404, "not_found", "Company not found")
    locations = await company_location_ids(ctx.cur, row["id"])
    require_company(ctx.access, FEATURE, action, row["id"], locations)
    return row


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="company",
        entity_id=after["id"],
        before=_snapshot(before) if before else None,
        after=_snapshot(after),
        request_id=ctx.request_id,
    )


@router.get("/companies", response_model=Page[CompanyOut], summary="List companies")
async def list_companies(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    search: str | None = None,
    name: str | None = None,
    code: str | None = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
) -> Page[CompanyOut]:
    params = PageParams(page=page, size=size)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        capsules = require_action(ctx.access, FEATURE, "company:portal:view")
        rows, total = await repo.page(
            ctx.cur,
            company_scope_sql(capsules),
            status=status,
            search=search,
            name=name,
            code=code,
            limit=params.size,
            offset=params.offset,
        )
    return Page[CompanyOut].build([_out(r) for r in rows], total, params)


@router.post("/companies", response_model=CompanyOut, status_code=201, summary="Create a company")
async def create_company(
    request: Request, claims: ClaimsDep, body: CompanyIn, x_company_id: CompanyHeader = None
) -> CompanyOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "company:portal:create")
            code = body.code or await next_code(ctx.cur, ctx.tenant_id, "company", "companies")
            row = await repo.insert(
                ctx.cur,
                {
                    "id": new_id(),
                    "tenant_id": ctx.tenant_id,
                    "name": body.name,
                    "code": code,
                    "description": body.description,
                },
            )
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", "A company with this code already exists") from exc
    return _out(row)


@router.get("/companies/{company_id}", response_model=CompanyOut, summary="Get a company")
async def get_company(
    request: Request, claims: ClaimsDep, company_id: str, x_company_id: CompanyHeader = None
) -> CompanyOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        row = await _load_for(ctx, company_id, "company:portal:view")
    return _out(row)


@router.put("/companies/{company_id}", response_model=CompanyOut, summary="Update a company")
async def update_company(
    request: Request,
    claims: ClaimsDep,
    company_id: str,
    body: CompanyIn,
    x_company_id: CompanyHeader = None,
) -> CompanyOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            before = await _load_for(ctx, company_id, "company:portal:edit", lock=True)
            fields = {"name": body.name, "description": body.description}
            if body.code:
                fields["code"] = body.code
            after = await repo.update(ctx.cur, before["id"], fields)
            await _log(ctx, "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", "A company with this code already exists") from exc
    return _out(after)


@router.post(
    "/companies/{company_id}/archive", response_model=CompanyOut, summary="Archive a company"
)
async def archive_company(
    request: Request, claims: ClaimsDep, company_id: str, x_company_id: CompanyHeader = None
) -> CompanyOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        before = await _load_for(ctx, company_id, "company:portal:archive", lock=True)
        if before["status"] == 2:
            return _out(before)  # already archived: nothing changes, nothing to log
        after = await repo.update(ctx.cur, before["id"], {"status": 2})
        await _log(ctx, "archive", before, after)
    return _out(after)
