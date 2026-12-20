"""Public API v1: users by the customer's own id (feature 011 T5; FR-011-17, 19; AC-011-03).

A new user gets the 002 invitation and takes a seat of their licence; over the seat limit the
create fails with `seat_limit_reached`. `active: false` archives the user (their sign-in is
disabled and the seat is freed); `active: true` on an archived user restores them. The Owner's
role and licence cannot change and the Owner cannot be archived, as in the product. The email
is the sign-in, so it cannot change through the API. An inactive person who has no user yet is
not created (the row fails with `inactive_not_created`), so a leaver in an HR export does not
take a seat.

A key acts with its own permission, not as a person, so the product's rule that a person can
only give access within their own (002 plan A9) has no person to compare with; the key may give
any assignable role (not Owner), which the full-access administrator who made the key chose to
allow by giving it `users:write`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from getaudits_shared.access_grant import GrantCapsule, GrantClaims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.public_api import Cursor, CursorPage, KeyGrant
from psycopg import AsyncCursor, sql

from getaudits_platform.public_access import capsules_for, require_covered
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.repo import users as repo
from getaudits_platform.routes.public.common import (
    Idem,
    check_external_id,
    key_transaction,
    lock_external_id,
    log_key_change,
    run_batch,
    unique_api_error,
)
from getaudits_platform.routes.users import _identity as identity_call
from getaudits_platform.schemas.public import (
    BatchIn,
    BatchOut,
    ExternalIdIn,
    PublicUser,
    RowError,
    UserBatchItem,
    UserPut,
)

router = APIRouter(tags=["users"])
FEATURE = "feat:users"
WRITE = "user:api:write"
NOT_FOUND = "User not found"
DUPLICATE_EMAIL = "A user with this email already exists"

_SELECT = sql.SQL(
    "SELECT v.*, x.external_id, mx.external_id AS manager_external_id FROM ({base}) v"
    " JOIN platform.users x ON x.id = v.id"
    " LEFT JOIN platform.users mx ON mx.id = v.reports_to_user_id"
).format(base=sql.SQL(repo._BASE))


def _out(row: dict[str, Any]) -> PublicUser:
    return PublicUser(
        id=row["id"],
        external_id=row["external_id"],
        name=row["name"],
        first_name=row["first_name"],
        last_name=row["last_name"],
        email=row["email"],
        mobile_country_code=row["mobile_country_code"],
        phone=row["phone"],
        licence_type=row["licence_type"],
        role_id=row["role_id"],
        role_name=row["role_name"],
        manager_id=row["reports_to_user_id"],
        manager_external_id=row["manager_external_id"],
        location_ids=list(row["responsible_location_ids"]),
        tags=list(row["tags"]),
        licence_expires_at=row["licence_expires_at"],
        status=row["display_status"],
        active=row["status"] != repo.ARCHIVED,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _json(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True)


async def _one(cur: AsyncCursor, column: str, value: str, *, lock: bool = False):
    if lock:
        await cur.execute(
            sql.SQL("SELECT id FROM platform.users WHERE {} = %s FOR UPDATE").format(
                sql.Identifier(column)
            ),
            (value,),
        )
        found = await cur.fetchone()
        if found is None:
            return None
        value, column = found["id"], "id"
    await cur.execute(
        _SELECT + sql.SQL(" WHERE {} = %s").format(sql.Identifier("x", column)), (value,)
    )
    return await cur.fetchone()


async def _role(cur: AsyncCursor, body: UserPut, current_role_id: str | None = None) -> str:
    """The role by id or name: active, for the user's licence, and not Owner unless it is the
    person's role already (so the Owner's own details can still be updated)."""
    if body.role_id is not None:
        try:
            role_id = normalize_id(body.role_id)
        except ValueError:
            raise ApiError(422, "invalid_role", "Role not found") from None
    else:
        await cur.execute(
            "SELECT id FROM platform.roles WHERE lower(name) = lower(%s) AND status = 1"
            " ORDER BY (licence_type = %s) DESC, id LIMIT 1",
            (body.role_name, body.licence_type),
        )
        found = await cur.fetchone()
        if found is None:
            raise ApiError(422, "invalid_role", "Role not found")
        role_id = found["id"]
    role = await repo.role(cur, role_id)
    if role is None or role["status"] != 1:
        raise ApiError(422, "invalid_role", "Role not found")
    if role["is_system"] and role["name"] == "Owner" and role_id != current_role_id:
        raise ApiError(422, "role_not_assignable", "The Owner role is given by support only")
    if role["licence_type"] != body.licence_type:
        raise ApiError(
            422,
            "role_licence_mismatch",
            f"Choose a role for the {body.licence_type.title()} licence",
        )
    return role_id


async def _locations(cur: AsyncCursor, capsules: list[GrantCapsule], body: UserPut) -> list[str]:
    """Responsible locations by id and external id: active, and inside the key's limits."""
    ids: list[str] = []
    for value in body.location_ids:
        try:
            ids.append(normalize_id(value))
        except ValueError:
            raise ApiError(422, "unknown_location", "A location does not exist") from None
    if body.location_external_ids:
        await cur.execute(
            "SELECT id, external_id FROM platform.locations WHERE external_id = ANY(%s)",
            (body.location_external_ids,),
        )
        found = {row["external_id"]: row["id"] for row in await cur.fetchall()}
        missing = [e for e in body.location_external_ids if e not in found]
        if missing:
            raise ApiError(
                422, "unknown_location", "A location does not exist", {"externalIds": missing}
            )
        ids.extend(found[e] for e in body.location_external_ids)
    ids = sorted(set(ids))
    active = await repo.active_locations(cur, ids)
    if len(active) != len(ids):
        raise ApiError(422, "unknown_location", "Choose active locations")
    for location_id, company_id in active.items():
        require_covered(capsules, company_id, location_id)
    return ids


async def _manager(cur: AsyncCursor, body: UserPut, user_id: str | None) -> str | None:
    if body.manager_external_id is None:
        return None
    await cur.execute(
        "SELECT id FROM platform.users WHERE external_id = %s", (body.manager_external_id,)
    )
    found = await cur.fetchone()
    if found is None:
        raise ApiError(422, "unknown_manager", "No user has this manager external id")
    manager_id = found["id"]
    if manager_id == user_id or (
        user_id is not None and user_id in await repo.reports_to_chain(cur, manager_id)
    ):
        raise ApiError(422, "invalid_reports_to", "This would make a reporting loop")
    return manager_id


async def _check_seat(cur: AsyncCursor, tier: str) -> None:
    limits = await repo.seat_limits(cur)
    if tier in limits and (await repo.seats_used(cur)).get(tier, 0) + 1 > limits[tier]:
        raise ApiError(409, "seat_limit_reached", f"No {tier.title()} licence seats are available")


async def upsert(
    request: Request,
    cur: AsyncCursor,
    grant: GrantClaims,
    capsules: list[GrantCapsule],
    request_id: str,
    external_id: str,
    body: UserPut,
) -> tuple[str, dict[str, Any]]:
    await lock_external_id(cur, "user", grant.tenant_id, external_id)
    before = await _one(cur, "external_id", external_id, lock=True)
    role_id = await _role(cur, body, before["role_id"] if before else None)
    locations = await _locations(cur, capsules, body)
    manager_id = await _manager(cur, body, before["id"] if before else None)
    fields: dict[str, Any] = {
        "first_name": body.first_name,
        "last_name": body.last_name,
        "name": f"{body.first_name} {body.last_name}",
        "mobile_country_code": body.mobile_country_code,
        "phone": body.phone,
        "licence_type": body.licence_type,
        "tags": body.tags,
        "reports_to_user_id": manager_id,
        "responsible_location_ids": locations,
        "licence_expires_at": body.licence_expires_at,
    }
    if before is None:
        return "created", await _create(
            request, cur, grant, request_id, external_id, body, fields, role_id
        )
    if body.email != before["email"]:
        raise ApiError(422, "email_locked", "A user's email cannot change through the API")
    changed = {
        k: v
        for k, v in fields.items()
        if (sorted(before[k]) if k == "responsible_location_ids" else before[k]) != v
    }
    role_changed = role_id != before["role_id"]
    archived = before["status"] == repo.ARCHIVED
    archive, restore = archived is False and not body.active, archived and body.active
    if before["is_owner"] and ("licence_type" in changed or role_changed or archive):
        raise ApiError(
            403, "owner_locked", "The Owner cannot be archived, nor their role or licence changed"
        )
    if not changed and not role_changed and not archive and not restore:
        return "unchanged", before
    if restore or ("licence_type" in changed and not archived and body.active):
        await _check_seat(cur, body.licence_type)
    if "tags" in changed:
        await tags_repo.check_labels(cur, grant.tenant_id, body.tags, before["tags"])
    if archive:
        changed["status"] = repo.ARCHIVED
    if restore:
        changed["status"] = repo.ACTIVE if before["last_active_at"] else repo.INVITED
    await repo.update(cur, before["id"], changed)
    if role_changed:
        await repo.set_role(cur, grant.tenant_id, before["id"], role_id)
    if archive:
        await identity_call(request, "disable", email=before["email"])
    if restore:
        await identity_call(request, "enable", email=before["email"])
    after = await _one(cur, "id", before["id"])
    action = "update"
    if list(changed) == ["status"] and not role_changed:
        action = "archive" if archive else "restore"
    await log_key_change(
        cur,
        grant,
        request_id,
        action=action,
        entity_type="user",
        entity_id=before["id"],
        before=_json(before),
        after=_json(after),
    )
    return "updated", after


async def _create(
    request: Request,
    cur: AsyncCursor,
    grant: GrantClaims,
    request_id: str,
    external_id: str,
    body: UserPut,
    fields: dict[str, Any],
    role_id: str,
) -> dict[str, Any]:
    if not body.active:
        raise ApiError(422, "inactive_not_created", "An inactive person is not created")
    if await repo.email_taken(cur, body.email):
        raise ApiError(409, "duplicate_email", DUPLICATE_EMAIL)
    await tags_repo.check_labels(cur, grant.tenant_id, body.tags)
    await _check_seat(cur, body.licence_type)
    user_id = new_id()
    await repo.insert(
        cur,
        {
            "id": user_id,
            "tenant_id": grant.tenant_id,
            "auth_subject": f"pending-{user_id}",
            "email": body.email,
            **{k: v for k, v in fields.items() if k != "responsible_location_ids"},
        },
    )
    await repo.update(
        cur,
        user_id,
        {
            "external_id": external_id,
            "responsible_location_ids": fields["responsible_location_ids"],
        },
    )
    await repo.set_role(cur, grant.tenant_id, user_id, role_id)
    # Last, so a refusal above never leaves a sign-in account; a failure here rolls back.
    sub = await identity_call(
        request,
        "invite",
        email=body.email,
        first_name=body.first_name,
        last_name=body.last_name,
        tenant_id=grant.tenant_id,
    )
    await repo.update(cur, user_id, {"auth_subject": sub})
    after = await _one(cur, "id", user_id)
    await log_key_change(
        cur,
        grant,
        request_id,
        action="invite",
        entity_type="user",
        entity_id=user_id,
        before=None,
        after=_json(after),
    )
    return after


@router.get(
    "/users",
    response_model=CursorPage[PublicUser],
    response_model_by_alias=True,
    summary="List users, newest first",
)
async def list_users(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    active: bool | None = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicUser]:
    capsules_for(grant, FEATURE, WRITE)
    where: list[sql.Composable] = [sql.SQL("true")]
    params: list[Any] = []
    if active is not None:
        where.append(sql.SQL("v.status <> 2" if active else "v.status = 2"))
    if updated_since is not None:
        where.append(sql.SQL("v.updated_at >= %s"))
        params.append(updated_since)
    if cursor.after is not None:
        created, row_id = cursor.after
        try:
            created_at = datetime.fromisoformat(created)
        except ValueError:
            raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
        where.append(sql.SQL("(v.created_at, v.id) < (%s, %s)"))
        params.extend([created_at, row_id])
    async with key_transaction(request, grant) as (cur, _, _):
        await cur.execute(
            _SELECT
            + sql.SQL(" WHERE {} ORDER BY v.created_at DESC, v.id DESC LIMIT %s").format(
                sql.SQL(" AND ").join(where)
            ),
            (*params, cursor.fetch),
        )
        rows = await cur.fetchall()
    return CursorPage[PublicUser].build(
        rows, cursor, _out, lambda r: r["created_at"].isoformat(), lambda r: r["id"]
    )


@router.get(
    "/users/{external_id}",
    response_model=PublicUser,
    response_model_by_alias=True,
    summary="Get a user by their external id",
)
async def get_user(request: Request, grant: KeyGrant, external_id: str) -> PublicUser:
    capsules_for(grant, FEATURE, WRITE)
    check_external_id(external_id)
    async with key_transaction(request, grant) as (cur, _, _):
        row = await _one(cur, "external_id", external_id)
    if row is None:
        raise ApiError(404, "not_found", NOT_FOUND)
    return _out(row)


@router.put(
    "/users/{external_id}",
    response_model=PublicUser,
    response_model_by_alias=True,
    responses={201: {"model": PublicUser, "description": "Created and invited"}},
    summary="Create (and invite) or update a user by their external id",
)
async def put_user(
    request: Request, grant: KeyGrant, idem: Idem, external_id: str, body: UserPut
) -> JSONResponse:
    capsules = capsules_for(grant, FEATURE, WRITE)
    check_external_id(external_id)
    try:
        async with key_transaction(request, grant) as (cur, now, request_id):
            stored = await idem.begin(cur, now)
            if stored is not None:
                return stored.response()
            outcome, row = await upsert(
                request, cur, grant, capsules, request_id, external_id, body
            )
            status = 201 if outcome == "created" else 200
            content = _json(row)
            await idem.finish(cur, now, status, content)
    except psycopg.errors.UniqueViolation as exc:
        raise unique_api_error(exc, ApiError(409, "duplicate_email", DUPLICATE_EMAIL)) from exc
    return JSONResponse(status_code=status, content=content)


@router.post(
    "/users/batch",
    response_model=BatchOut,
    response_model_by_alias=True,
    summary="Create (and invite) or update up to 500 users, each reported on its own",
)
async def batch_users(request: Request, grant: KeyGrant, idem: Idem, body: BatchIn) -> JSONResponse:
    capsules = capsules_for(grant, FEATURE, WRITE)
    async with key_transaction(request, grant) as (cur, now, request_id):
        stored = await idem.begin(cur, now)
        if stored is not None:
            return stored.response()

        async def one(item: UserBatchItem) -> tuple[str, dict[str, Any]]:
            return await upsert(request, cur, grant, capsules, request_id, item.external_id, item)

        duplicate = RowError(code="duplicate_email", message=DUPLICATE_EMAIL)
        content = await run_batch(cur, body.items, UserBatchItem, one, duplicate)
        await idem.finish(cur, now, 200, content)
    return JSONResponse(status_code=200, content=content)


@router.post(
    "/users/{user_id}/external-id",
    response_model=PublicUser,
    response_model_by_alias=True,
    summary="Link a user made in the product to an external id, once",
)
async def link_user(
    request: Request, grant: KeyGrant, user_id: str, body: ExternalIdIn
) -> PublicUser:
    capsules_for(grant, FEATURE, WRITE)
    try:
        wanted = normalize_id(user_id)
    except ValueError:
        raise ApiError(404, "not_found", NOT_FOUND) from None
    try:
        async with key_transaction(request, grant) as (cur, _, request_id):
            await lock_external_id(cur, "user", grant.tenant_id, body.external_id)
            before = await _one(cur, "id", wanted, lock=True)
            if before is None:
                raise ApiError(404, "not_found", NOT_FOUND)
            if before["external_id"] == body.external_id:
                return _out(before)
            if before["external_id"] is not None:
                raise ApiError(
                    409, "external_id_already_set", "This user already has an external id"
                )
            await repo.update(cur, wanted, {"external_id": body.external_id})
            after = await _one(cur, "id", wanted)
            await log_key_change(
                cur,
                grant,
                request_id,
                action="update",
                entity_type="user",
                entity_id=wanted,
                before=_json(before),
                after=_json(after),
            )
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(
            409, "external_id_taken", "Another user already has this external id"
        ) from exc
    return _out(after)
