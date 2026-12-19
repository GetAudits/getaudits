"""Users API (feature 002 T5; FR-002-05 to 15; AC-002-01, 03 to 07; plan A6, A7, A9, A11).

The users list is not filtered by data scope: a user belongs to the tenant, not to a company.
What protects access is the grant ceiling on every role and licence an administrator assigns.
"""

import asyncio
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.pagination import Page, PageParams

from getaudits_platform.access import check_company_header, require_action
from getaudits_platform.ceiling import Requested
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.entitlements import build_entitlement
from getaudits_platform.grant_check import enforce_sets, requested_from_row
from getaudits_platform.identity import IdentityError
from getaudits_platform.policy_payload import with_dynamic
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.repo import users as repo
from getaudits_platform.schemas.users import (
    ActivityOut,
    LicenceSeatsOut,
    PeopleTreeOut,
    PersonNode,
    ResponsibleAtLocation,
    ResponsibleOut,
    ResponsibleUser,
    SeatsOut,
    UserInvite,
    UserOut,
    UserUpdate,
)

router = APIRouter(tags=["users"])
FEATURE = "feat:users"
SIZES = (10, 15, 25, 50, 100)
TIERS = ("FULL", "LITE", "GUEST")
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]


def _out(row: dict[str, Any]) -> UserOut:
    return UserOut.model_validate(row)


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True, exclude={"last_active_at"})


def _path_id(value: str) -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", "User not found") from exc


def _params(page: int, size: int) -> PageParams:
    """Page sizes are fixed for every 002 list (FR-002-01)."""
    if size not in SIZES:
        raise ApiError(
            422, "invalid_size", f"Page size must be one of {', '.join(map(str, SIZES))}"
        )
    return PageParams(page=page, size=size)


page_params = _params


async def _log(ctx: RequestContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="user",
        entity_id=after["id"],
        before=_snapshot(before) if before else None,
        after=_snapshot(after),
        request_id=ctx.request_id,
    )


async def _load(ctx: RequestContext, user_id: str, *, lock: bool = False) -> dict[str, Any]:
    row = await repo.get(ctx.cur, _path_id(user_id), for_update=lock)
    if row is None:
        raise ApiError(404, "not_found", "User not found")
    return row


async def _identity(request: Request, method: str, **params: Any) -> Any:
    provider = request.app.state.identity
    if provider is None:
        raise ApiError(503, "identity_unavailable", "Sign-in accounts cannot be managed now")
    try:
        return await asyncio.to_thread(getattr(provider, method), **params)
    except IdentityError as exc:
        if exc.code == "identity_exists":
            raise ApiError(
                409, "duplicate_email", "A sign-in account exists for this email"
            ) from exc
        if exc.code == "identity_not_found":
            raise ApiError(409, "identity_not_found", "No sign-in account for this user") from exc
        raise ApiError(
            503, "identity_unavailable", "Sign-in accounts cannot be managed now"
        ) from exc


async def _check_seat(ctx: RequestContext, tier: str) -> None:
    limits = await repo.seat_limits(ctx.cur)
    if tier not in limits:
        return
    used = (await repo.seats_used(ctx.cur)).get(tier, 0)
    if used + 1 > limits[tier]:
        raise ApiError(409, "no_seats", f"No {tier.title()} licence seats are available")


async def _check_role(ctx: RequestContext, role_id: str, tier: str) -> dict[str, Any]:
    """The role exists, is assignable, matches the licence and is within the caller's access."""
    role = await repo.role(ctx.cur, role_id)
    if role is None or role["status"] != 1:
        raise ApiError(422, "invalid_role", "Role not found")
    if role["is_system"] and role["name"] == "Owner":
        raise ApiError(422, "role_not_assignable", "The Owner role is given by support only")
    if role["licence_type"] != tier:
        raise ApiError(
            422, "role_licence_mismatch", f"Choose a role for the {tier.title()} licence"
        )
    sets = [Requested(tier=tier, grants={})]
    for row in await repo.role_policies(ctx.cur, role_id):
        sets.append(await requested_from_row(ctx.cur, row))
    await enforce_sets(ctx, sets)
    return role


async def _check_reports_to(ctx: RequestContext, user_id: str | None, manager_id: str) -> None:
    if manager_id == user_id or await repo.get(ctx.cur, manager_id) is None:
        raise ApiError(422, "invalid_reports_to", "Reports to must be another user")
    if user_id is not None and user_id in await repo.reports_to_chain(ctx.cur, manager_id):
        raise ApiError(422, "invalid_reports_to", "This would make a reporting loop")


@router.get("/users", response_model=Page[UserOut], summary="List users")
async def list_users(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    search: str | None = None,
    licence: Annotated[str | None, Query(pattern="^(FULL|LITE|GUEST)$")] = None,
    role_id: Annotated[str | None, Query(alias="roleId")] = None,
    tag: str | None = None,
    reports_to: Annotated[str | None, Query(alias="reportsTo")] = None,
    status: Annotated[
        str | None,
        Query(
            pattern="^(active|invited|expired|archived)$", description="Default: all but archived"
        ),
    ] = None,
    expires_before: Annotated[datetime | None, Query(alias="expiresBefore")] = None,
    access: Annotated[str | None, Query(pattern="^(none|defined)$")] = None,
    sort: str = "name",
) -> Page[UserOut]:
    params = _params(page, size)
    if sort.lstrip("-") not in repo.SORTS:
        raise ApiError(422, "invalid_sort", f"Sort by one of {', '.join(repo.SORTS)}")
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:view")
        rows, total = await repo.page(
            ctx.cur,
            search=search,
            licence=licence,
            role_id=role_id,
            tag=tag,
            reports_to=reports_to,
            status=status,
            expires_before=expires_before,
            access=access,
            sort=sort,
            limit=params.size,
            offset=params.offset,
        )
    return Page[UserOut].build([_out(r) for r in rows], total, params)


@router.post("/users/invite", response_model=UserOut, status_code=201, summary="Invite a person")
async def invite_user(
    request: Request, claims: ClaimsDep, body: UserInvite, x_company_id: CompanyHeader = None
) -> UserOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:create")
        if await repo.email_taken(ctx.cur, body.email):
            raise ApiError(409, "duplicate_email", "A user with this email already exists")
        await _check_role(ctx, body.role_id, body.licence_type)
        await _check_seat(ctx, body.licence_type)
        if body.reports_to_user_id:
            await _check_reports_to(ctx, None, body.reports_to_user_id)
        await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags)
        user_id = new_id()
        await repo.insert(
            ctx.cur,
            {
                "id": user_id,
                "tenant_id": ctx.tenant_id,
                "auth_subject": f"pending-{user_id}",
                "name": f"{body.first_name} {body.last_name}",
                "first_name": body.first_name,
                "last_name": body.last_name,
                "email": body.email,
                "mobile_country_code": body.mobile_country_code,
                "phone": body.phone,
                "licence_type": body.licence_type,
                "tags": body.tags,
                "reports_to_user_id": body.reports_to_user_id,
                "licence_expires_at": body.licence_expires_at,
            },
        )
        await repo.set_role(ctx.cur, ctx.tenant_id, user_id, body.role_id)
        # Last, so a refusal above never leaves a sign-in account; a failure here rolls back.
        sub = await _identity(
            request,
            "invite",
            email=body.email,
            first_name=body.first_name,
            last_name=body.last_name,
            tenant_id=ctx.tenant_id,
        )
        await repo.update(ctx.cur, user_id, {"auth_subject": sub})
        row = await repo.get(ctx.cur, user_id)
        await _log(ctx, "invite", None, row)
    return _out(row)


@router.get("/users/people-tree", response_model=PeopleTreeOut, summary="Reports-to tree")
async def people_tree(
    request: Request, claims: ClaimsDep, x_company_id: CompanyHeader = None
) -> PeopleTreeOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:view")
        rows = await repo.people(ctx.cur)
    return PeopleTreeOut(items=[PersonNode.model_validate(r) for r in rows])


SCHEDULES = "feat:schedules"
RESPONSIBLE_CALLER_ACTIONS = ((FEATURE, "user:portal:view"), (SCHEDULES, "schedule:portal:create"))


def _ids_param(values: list[str]) -> list[str]:
    if not values or len(values) > 100:
        raise ApiError(422, "invalid_locations", "Give between 1 and 100 location ids")
    try:
        return sorted({normalize_id(v) for v in values})
    except ValueError as exc:
        raise ApiError(422, "invalid_locations", "Location ids must be 32-character ids") from exc


@router.get(
    "/users/responsible",
    response_model=ResponsibleOut,
    summary="Users responsible for each location (schedules, FR-004-04)",
)
async def responsible_users(
    request: Request,
    claims: ClaimsDep,
    location_ids: Annotated[list[str], Query(alias="locationIds")] = [],  # noqa: B006  (FastAPI reads list defaults per request)
) -> ResponsibleOut:
    """A user is responsible for a location when it is in their responsible locations and one
    of their usable permission sets grants a schedules action and covers it (004 plan A6)."""
    wanted = _ids_param(location_ids)
    async with request_context(request, claims) as ctx:
        capsules = [
            c
            for feature, action in RESPONSIBLE_CALLER_ACTIONS
            for c in ctx.access.entitlement.capsules
            if c.grants_action(feature, action)
        ]
        if not capsules:
            raise ApiError(403, "forbidden", "Not allowed: user:portal:view")
        companies = await repo.active_locations(ctx.cur, wanted)
        unknown = [loc for loc in wanted if loc not in companies]
        if unknown:
            raise ApiError(
                422, "unknown_location", "No active location has that id", {"locationIds": unknown}
            )
        if not all(any(c.covers_location(companies[loc], loc) for c in capsules) for loc in wanted):
            raise ApiError(403, "out_of_scope", "Location is outside your entitlement")
        candidates = await repo.responsible_candidates(ctx.cur, wanted)
        rows = await repo.policies_of_users(ctx.cur, [u["id"] for u in candidates])
        by_user: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            by_user.setdefault(row["user_id"], []).append(await with_dynamic(ctx.cur, row))
    found: dict[str, list[ResponsibleUser]] = {loc: [] for loc in wanted}
    for user in candidates:
        usable = [
            c
            for c in build_entitlement(
                user["licence_type"], by_user.get(user["id"], [])
            ).entitlement.capsules
            if c.grants.get(SCHEDULES)
        ]
        for loc in user["responsible"]:
            if loc in found and any(c.covers_location(companies[loc], loc) for c in usable):
                found[loc].append(ResponsibleUser(id=user["id"], name=user["name"]))
    return ResponsibleOut(
        items=[ResponsibleAtLocation(location_id=loc, users=found[loc]) for loc in wanted]
    )


@router.get("/licence-seats", response_model=LicenceSeatsOut, summary="Seats per licence tier")
async def licence_seats(
    request: Request, claims: ClaimsDep, x_company_id: CompanyHeader = None
) -> LicenceSeatsOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:view")
        used = await repo.seats_used(ctx.cur)
        limits = await repo.seat_limits(ctx.cur)
        no_access = await repo.no_access_count(ctx.cur)
    tiers = []
    for tier in TIERS:
        seats = limits.get(tier)
        n = used.get(tier, 0)
        available = None if seats is None else max(seats - n, 0)
        tiers.append(SeatsOut(licence_type=tier, used=n, seats=seats, available=available))
    return LicenceSeatsOut(tiers=tiers, no_access_count=no_access)


@router.get("/users/{user_id}", response_model=UserOut, summary="Get a user")
async def get_user(
    request: Request, claims: ClaimsDep, user_id: str, x_company_id: CompanyHeader = None
) -> UserOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:view")
        row = await _load(ctx, user_id)
    return _out(row)


@router.put("/users/{user_id}", response_model=UserOut, summary="Edit a user")
async def update_user(
    request: Request,
    claims: ClaimsDep,
    user_id: str,
    body: UserUpdate,
    x_company_id: CompanyHeader = None,
) -> UserOut:
    sent = body.model_dump(exclude_unset=True)
    for key in ("first_name", "last_name", "licence_type", "role_id"):
        if sent.get(key, "") is None:
            sent.pop(key)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:edit")
        before = await _load(ctx, user_id, lock=True)
        tier = sent.pop("licence_type", before["licence_type"])
        role_id = sent.pop("role_id", before["role_id"])
        tier_changed = tier != before["licence_type"]
        role_changed = role_id != before["role_id"]
        if before["is_owner"] and (tier_changed or role_changed):
            raise ApiError(403, "owner_locked", "The Owner's role and licence cannot be changed")
        if tier_changed or role_changed:
            if role_id is None:
                raise ApiError(422, "invalid_role", "Choose a role")
            await _check_role(ctx, role_id, tier)
            if tier_changed and before["status"] != repo.ARCHIVED:
                await _check_seat(ctx, tier)
        if sent.get("reports_to_user_id"):
            await _check_reports_to(ctx, before["id"], sent["reports_to_user_id"])
        if sent.get("responsible_location_ids"):
            known = await repo.location_companies(ctx.cur)
            if any(loc not in known for loc in sent["responsible_location_ids"]):
                raise ApiError(422, "invalid_location", "Choose active locations")
        for key in ("tags", "responsible_location_ids"):
            if key in sent and sent[key] is None:
                sent[key] = []
        if sent.get("tags"):
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, sent["tags"], before["tags"])
        if "first_name" in sent or "last_name" in sent:
            first = sent.get("first_name", before["first_name"]) or ""
            last = sent.get("last_name", before["last_name"]) or ""
            sent["name"] = f"{first} {last}".strip() or before["name"]
        if tier_changed:
            sent["licence_type"] = tier
        await repo.update(ctx.cur, before["id"], sent)
        if role_changed:
            await repo.set_role(ctx.cur, ctx.tenant_id, before["id"], role_id)
        after = await repo.get(ctx.cur, before["id"])
        await _log(ctx, "update", before, after)
    return _out(after)


@router.post("/users/{user_id}/resend-invite", response_model=UserOut, summary="Resend invite")
async def resend_invite(
    request: Request, claims: ClaimsDep, user_id: str, x_company_id: CompanyHeader = None
) -> UserOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:create")
        row = await _load(ctx, user_id)
        if row["status"] != repo.INVITED:
            raise ApiError(409, "not_invited", "Only invited users can be sent the invite again")
        await _identity(request, "resend", email=row["email"])
        await _log(ctx, "resend_invite", row, row)
    return _out(row)


@router.post("/users/{user_id}/archive", response_model=UserOut, summary="Archive a user")
async def archive_user(
    request: Request, claims: ClaimsDep, user_id: str, x_company_id: CompanyHeader = None
) -> UserOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:archive")
        before = await _load(ctx, user_id, lock=True)
        if before["is_owner"]:
            raise ApiError(403, "owner_locked", "The Owner cannot be archived")
        if before["id"] == ctx.user["id"]:
            raise ApiError(409, "cannot_archive_self", "You cannot archive yourself")
        if before["status"] == repo.ARCHIVED:
            return _out(before)  # already archived: nothing changes, nothing to log
        await repo.update(ctx.cur, before["id"], {"status": repo.ARCHIVED})
        after = await repo.get(ctx.cur, before["id"])
        await _identity(request, "disable", email=before["email"])
        await _log(ctx, "archive", before, after)
    return _out(after)


@router.post("/users/{user_id}/restore", response_model=UserOut, summary="Restore a user")
async def restore_user(
    request: Request, claims: ClaimsDep, user_id: str, x_company_id: CompanyHeader = None
) -> UserOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:archive")
        before = await _load(ctx, user_id, lock=True)
        if before["status"] != repo.ARCHIVED:
            return _out(before)
        await _check_seat(ctx, before["licence_type"])
        status = repo.ACTIVE if before["last_active_at"] else repo.INVITED
        await repo.update(ctx.cur, before["id"], {"status": status})
        after = await repo.get(ctx.cur, before["id"])
        await _identity(request, "enable", email=before["email"])
        await _log(ctx, "restore", before, after)
    return _out(after)


@router.get("/users/{user_id}/activity", response_model=Page[ActivityOut], summary="User log")
async def user_activity(
    request: Request,
    claims: ClaimsDep,
    user_id: str,
    x_company_id: CompanyHeader = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
) -> Page[ActivityOut]:
    params = _params(page, size)
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "user:portal:view")
        row = await _load(ctx, user_id)
        rows, total = await repo.activity(
            ctx.cur, row["id"], limit=params.size, offset=params.offset
        )
    return Page[ActivityOut].build([ActivityOut.model_validate(r) for r in rows], total, params)
