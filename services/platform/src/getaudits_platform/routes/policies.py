"""Permission sets API (feature 002 T7; FR-002-21 to 28; AC-002-09 to 11, 13; plan A5).

A set in use by an active role keeps its licence tier: changing it would change the roles'
tiers and take them from their users, so the set must be removed from its roles first.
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
from getaudits_platform.entitlements import policy_view
from getaudits_platform.features import tier_violations
from getaudits_platform.grant_check import enforce_set, requested_from_row
from getaudits_platform.policy_payload import (
    build_payload,
    extras_from_grants,
    grants_for,
    levels_from_grants,
)
from getaudits_platform.repo import access as repo
from getaudits_platform.repo import departments as departments_repo
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.routes.users import page_params
from getaudits_platform.schemas.access import PolicyIn, PolicyOut

router = APIRouter(tags=["permission sets"])
FEATURE = "feat:policies"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _levels_of(row: dict[str, Any]) -> dict[str, str]:
    return levels_from_grants(policy_view(row).capsule.grants)


def _out(row: dict[str, Any]) -> PolicyOut:
    payload = row.get("policy_payload") or {}
    grants = policy_view(row).capsule.grants
    levels = levels_from_grants(grants)
    return PolicyOut.model_validate(
        {
            **row,
            "levels": levels,
            "extras": extras_from_grants(grants),
            "company_ids": payload.get("entityIds") or [],
            "location_ids": payload.get("locationIds") or [],
            "location_tags": payload.get("locationTags") or [],
            "hierarchy_node_ids": payload.get("hierarchyNodeIds") or [],
            "department_ids": payload.get("departmentIds") or [],
            "checklist_ids": payload.get("checklistIds") or [],
            "checklist_tag_ids": payload.get("checklistTagIds") or [],
        }
    )


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(
        mode="json", by_alias=True, exclude={"role_count", "user_count", "updated_at"}
    )


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="policy",
        entity_id=after["id"],
        before=_snapshot(before) if before else None,
        after=_snapshot(after),
        request_id=ctx.request_id,
    )


async def _load(ctx: RequestContext, policy_id: str, *, lock: bool = False) -> dict[str, Any]:
    try:
        pid = normalize_id(policy_id)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Permission set not found") from exc
    row = await repo.get_policy(ctx.cur, pid, lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Permission set not found")
    return row


def _not_system(row: dict[str, Any]) -> None:
    if row["is_system"]:
        raise ApiError(403, "system_record", "System permission sets cannot be changed")


def _payload(body: PolicyIn) -> dict[str, Any]:
    violations = tier_violations(body.licence_type, grants_for(body.levels, body.extras))
    if violations:
        raise ApiError(
            422,
            "above_licence",
            f"These levels cannot be granted with a {body.licence_type.title()} licence",
            {"violations": [{"feature": f, "action": a, "reason": r} for f, a, r in violations]},
        )
    return build_payload(
        body.levels,
        company_ids=body.company_ids,
        location_ids=body.location_ids,
        location_tags=body.location_tags,
        hierarchy_node_ids=body.hierarchy_node_ids,
        department_ids=body.department_ids,
        checklist_ids=body.checklist_ids,
        checklist_tag_ids=body.checklist_tag_ids,
        extras=body.extras,
    )


def _as_row(row_id: str, body: PolicyIn, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row_id,
        "name": body.name,
        "licence_type": body.licence_type,
        "is_system": False,
        "policy_payload": payload,
    }


@router.get("/policies", response_model=Page[PolicyOut], summary="List permission sets")
async def list_policies(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    search: str | None = None,
    licence: Annotated[str | None, Query(pattern="^(FULL|LITE|GUEST)$")] = None,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
    feature: Annotated[
        str | None, Query(max_length=64, description="Sets granting this feature at any level")
    ] = None,
    scope: Annotated[
        str | None, Query(pattern="^(all|limited)$", description="All data or a selection")
    ] = None,
    data_scope: Annotated[
        str | None,
        Query(
            alias="dataScope",
            pattern="^(companies|locations|tags|hierarchy|departments)$",
            description="Sets selecting data this way",
        ),
    ] = None,
    roles: Annotated[str | None, Query(pattern="^(used|unused)$")] = None,
    users: Annotated[str | None, Query(pattern="^(with|without)$")] = None,
) -> Page[PolicyOut]:
    params = page_params(page, size)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "policy:portal:view")
        system_ids = (
            await repo.system_policy_ids_with(ctx.cur, _levels_of, feature) if feature else []
        )
        rows, total = await repo.policy_page(
            ctx.cur,
            status=status,
            search=search,
            licence=licence,
            limit=params.size,
            offset=params.offset,
            feature=feature,
            feature_system_ids=system_ids,
            scope=scope,
            data_scope=data_scope,
            roles=roles,
            users=users,
        )
    return Page[PolicyOut].build([_out(r) for r in rows], total, params)


@router.post("/policies", response_model=PolicyOut, status_code=201, summary="Create a set")
async def create_policy(
    request: Request, claims: ClaimsDep, body: PolicyIn, x_company_id: CompanyHeader = None
) -> PolicyOut:
    payload = _payload(body)
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "policy:portal:create")
            policy_id = new_id()
            await departments_repo.check_ids(ctx.cur, body.department_ids)
            await repo.check_selection(ctx.cur, body.location_ids, body.hierarchy_node_ids)
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.location_tags)
            await tags_repo.check_ids(ctx.cur, body.checklist_tag_ids, field="checklistTagIds")
            requested = await requested_from_row(ctx.cur, _as_row(policy_id, body, payload))
            await enforce_set(ctx, requested)
            await repo.insert_policy(
                ctx.cur,
                {
                    "id": policy_id,
                    "tenant_id": ctx.tenant_id,
                    "name": body.name,
                    "description": body.description,
                    "licence_type": body.licence_type,
                    "policy_payload": payload,
                },
            )
            row = await repo.get_policy(ctx.cur, policy_id)
            await _log(ctx, "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", "A permission set with this name exists") from exc
    return _out(row)


@router.get("/policies/{policy_id}", response_model=PolicyOut, summary="Get a permission set")
async def get_policy(
    request: Request, claims: ClaimsDep, policy_id: str, x_company_id: CompanyHeader = None
) -> PolicyOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "policy:portal:view")
        row = await _load(ctx, policy_id)
    return _out(row)


@router.put("/policies/{policy_id}", response_model=PolicyOut, summary="Edit a permission set")
async def update_policy(
    request: Request,
    claims: ClaimsDep,
    policy_id: str,
    body: PolicyIn,
    x_company_id: CompanyHeader = None,
) -> PolicyOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "policy:portal:edit")
            before = await _load(ctx, policy_id, lock=True)
            _not_system(before)
            payload = _payload(body)
            if body.licence_type != before["licence_type"] and await repo.policy_in_active_roles(
                ctx.cur, before["id"]
            ):
                raise ApiError(
                    409, "policy_in_use", "Remove this set from its roles to change its licence"
                )
            stored = before["policy_payload"] or {}
            await departments_repo.check_ids(
                ctx.cur, body.department_ids, stored.get("departmentIds") or []
            )
            await tags_repo.check_labels(
                ctx.cur, ctx.tenant_id, body.location_tags, stored.get("locationTags") or []
            )
            await tags_repo.check_ids(
                ctx.cur,
                body.checklist_tag_ids,
                stored.get("checklistTagIds") or [],
                field="checklistTagIds",
            )
            await repo.check_selection(
                ctx.cur,
                body.location_ids,
                body.hierarchy_node_ids,
                stored.get("locationIds") or [],
                stored.get("hierarchyNodeIds") or [],
            )
            requested = await requested_from_row(ctx.cur, _as_row(before["id"], body, payload))
            existing = await requested_from_row(ctx.cur, before)
            await enforce_set(ctx, requested, existing)
            await repo.update_policy(
                ctx.cur,
                before["id"],
                {
                    "name": body.name,
                    "description": body.description,
                    "licence_type": body.licence_type,
                    "policy_payload": payload,
                },
            )
            after = await repo.get_policy(ctx.cur, before["id"])
            await _log(ctx, "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", "A permission set with this name exists") from exc
    return _out(after)


async def _set_status(request: Request, claims: Claims, policy_id: str, status: int, header):
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, header)
        require_action(ctx.access, FEATURE, "policy:portal:archive")
        before = await _load(ctx, policy_id, lock=True)
        _not_system(before)
        if before["status"] == status:
            return _out(before)
        if status == 2 and await repo.policy_in_active_roles(ctx.cur, before["id"]):
            raise ApiError(409, "policy_in_use", "Remove this set from its roles first")
        await repo.update_policy(ctx.cur, before["id"], {"status": status})
        after = await repo.get_policy(ctx.cur, before["id"])
        await _log(ctx, action, before, after)
    return _out(after)


@router.post("/policies/{policy_id}/archive", response_model=PolicyOut, summary="Archive a set")
async def archive_policy(
    request: Request, claims: ClaimsDep, policy_id: str, x_company_id: CompanyHeader = None
) -> PolicyOut:
    return await _set_status(request, claims, policy_id, 2, x_company_id)


@router.post("/policies/{policy_id}/restore", response_model=PolicyOut, summary="Restore a set")
async def restore_policy(
    request: Request, claims: ClaimsDep, policy_id: str, x_company_id: CompanyHeader = None
) -> PolicyOut:
    return await _set_status(request, claims, policy_id, 1, x_company_id)
