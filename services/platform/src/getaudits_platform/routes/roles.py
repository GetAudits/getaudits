"""Roles API (feature 002 T7; FR-002-16 to 20; AC-002-08, 09; plan A8).

A role's tier is the highest tier among its sets (spec Q4). When an edit changes the tier, the
users holding the role would no longer match it: the API lists them (409 `tier_change`) and, once
confirmed, takes the role from them, so they keep their licence but have no access until given
a matching role.
"""

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.pagination import Page

from getaudits_platform.access import check_company_header, require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.entitlements import TIER_RANK
from getaudits_platform.grant_check import enforce_sets, requested_from_row
from getaudits_platform.repo import access as repo
from getaudits_platform.routes.users import page_params
from getaudits_platform.schemas.access import RoleIn, RoleOut

router = APIRouter(tags=["roles"])
FEATURE = "feat:roles"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _out(row: dict[str, Any]) -> RoleOut:
    return RoleOut.model_validate(row)


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True, exclude={"user_count", "updated_at"})


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="role",
        entity_id=after["id"],
        before=_snapshot(before) if before else None,
        after=_snapshot(after),
        request_id=ctx.request_id,
    )


async def _load(ctx: RequestContext, role_id: str, *, lock: bool = False) -> dict[str, Any]:
    try:
        rid = normalize_id(role_id)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Role not found") from exc
    row = await repo.get_role(ctx.cur, rid, lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Role not found")
    return row


def _not_system(row: dict[str, Any]) -> None:
    if row["is_system"]:
        raise ApiError(403, "system_record", "System roles cannot be changed")


async def _sets(ctx: RequestContext, policy_ids: list[str]) -> tuple[list[dict], str]:
    """The chosen active sets and the role tier they give."""
    ids = sorted(set(policy_ids))
    if not ids:
        raise ApiError(422, "invalid_policies", "Choose at least one permission set")
    rows = await repo.policies_by_id(ctx.cur, ids)
    if len(rows) != len(ids) or any(r["status"] != 1 for r in rows):
        raise ApiError(422, "invalid_policies", "Choose active permission sets")
    if any(r["is_system"] and r["name"] == "Owner" for r in rows):
        raise ApiError(422, "invalid_policies", "The Owner set is given by support only")
    tier = max((r["licence_type"] for r in rows), key=TIER_RANK.__getitem__)
    return rows, tier


@router.get("/roles", response_model=Page[RoleOut], summary="List roles")
async def list_roles(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    search: str | None = None,
    licence: Annotated[str | None, Query(pattern="^(FULL|LITE|GUEST)$")] = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
) -> Page[RoleOut]:
    params = page_params(page, size)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "role:portal:view")
        rows, total = await repo.role_page(
            ctx.cur,
            status=status,
            search=search,
            licence=licence,
            limit=params.size,
            offset=params.offset,
        )
    return Page[RoleOut].build([_out(r) for r in rows], total, params)


@router.post("/roles", response_model=RoleOut, status_code=201, summary="Create a role")
async def create_role(
    request: Request, claims: ClaimsDep, body: RoleIn, x_company_id: CompanyHeader = None
) -> RoleOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "role:portal:create")
            rows, tier = await _sets(ctx, body.policy_ids)
            await enforce_sets(ctx, [await requested_from_row(ctx.cur, r) for r in rows])
            role_id = new_id()
            await repo.insert_role(
                ctx.cur,
                {
                    "id": role_id,
                    "tenant_id": ctx.tenant_id,
                    "name": body.name,
                    "description": body.description,
                    "licence_type": tier,
                },
            )
            await repo.set_role_policies(ctx.cur, ctx.tenant_id, role_id, [r["id"] for r in rows])
            row = await repo.get_role(ctx.cur, role_id)
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", "A role with this name exists") from exc
    return _out(row)


@router.get("/roles/{role_id}", response_model=RoleOut, summary="Get a role")
async def get_role(
    request: Request, claims: ClaimsDep, role_id: str, x_company_id: CompanyHeader = None
) -> RoleOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "role:portal:view")
        row = await _load(ctx, role_id)
    return _out(row)


@router.put("/roles/{role_id}", response_model=RoleOut, summary="Edit a role")
async def update_role(
    request: Request,
    claims: ClaimsDep,
    role_id: str,
    body: RoleIn,
    x_company_id: CompanyHeader = None,
    confirm: Annotated[bool, Query(description="Apply a tier change that takes the role")] = False,
) -> RoleOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "role:portal:edit")
            before = await _load(ctx, role_id, lock=True)
            _not_system(before)
            rows, tier = await _sets(ctx, body.policy_ids)
            held = {p["id"] for p in before["policies"]}
            added = [r for r in rows if r["id"] not in held]
            await enforce_sets(ctx, [await requested_from_row(ctx.cur, r) for r in added])
            if tier != before["licence_type"]:
                users = await repo.role_users(ctx.cur, before["id"])
                if users and not confirm:
                    raise ApiError(
                        409,
                        "tier_change",
                        f"The role would become {tier.title()}; these users would lose it",
                        {"newTier": tier, "users": [dict(u) for u in users]},
                    )
                await repo.remove_role_from_users(ctx.cur, before["id"], [u["id"] for u in users])
            await repo.update_role(
                ctx.cur,
                before["id"],
                {"name": body.name, "description": body.description, "licence_type": tier},
            )
            await repo.set_role_policies(
                ctx.cur, ctx.tenant_id, before["id"], [r["id"] for r in rows]
            )
            after = await repo.get_role(ctx.cur, before["id"])
            await _log(ctx, "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", "A role with this name exists") from exc
    return _out(after)


async def _set_status(request: Request, claims: Claims, role_id: str, status: int, header):
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, header)
        require_action(ctx.access, FEATURE, "role:portal:archive")
        before = await _load(ctx, role_id, lock=True)
        _not_system(before)
        if before["status"] == status:
            return _out(before)
        if status == 2 and await repo.role_users(ctx.cur, before["id"]):
            raise ApiError(409, "role_in_use", "Move this role's users to another role first")
        await repo.update_role(ctx.cur, before["id"], {"status": status})
        after = await repo.get_role(ctx.cur, before["id"])
        await _log(ctx, "archive" if status == 2 else "restore", before, after)
    return _out(after)


@router.post("/roles/{role_id}/archive", response_model=RoleOut, summary="Archive a role")
async def archive_role(
    request: Request, claims: ClaimsDep, role_id: str, x_company_id: CompanyHeader = None
) -> RoleOut:
    return await _set_status(request, claims, role_id, 2, x_company_id)


@router.post("/roles/{role_id}/restore", response_model=RoleOut, summary="Restore a role")
async def restore_role(
    request: Request, claims: ClaimsDep, role_id: str, x_company_id: CompanyHeader = None
) -> RoleOut:
    return await _set_status(request, claims, role_id, 1, x_company_id)
