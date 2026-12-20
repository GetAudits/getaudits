"""Public API v1: departments by the customer's own id (feature 011 T5; FR-011-18, 19).

The same shape as locations (T4): put by external id, list, get, batch of up to 500, link a
department made in the product once. Departments belong to the tenant, not to a company, so a
key's company and location limits do not narrow them. `departments:write` gives
`department:api:write`, which also allows reading.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from getaudits_shared.access_grant import GrantClaims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.public_api import Cursor, CursorPage, KeyGrant
from psycopg import AsyncCursor, sql

from getaudits_platform.public_access import capsules_for
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.routes.public.common import (
    Idem,
    check_external_id,
    key_transaction,
    lock_external_id,
    log_key_change,
    run_batch,
    unique_api_error,
)
from getaudits_platform.schemas.public import (
    BatchIn,
    BatchOut,
    DepartmentBatchItem,
    DepartmentPut,
    ExternalIdIn,
    PublicDepartment,
    RowError,
)

router = APIRouter(tags=["departments"])
FEATURE = "feat:departments"
WRITE = "department:api:write"
ACTIVE, ARCHIVED = 1, 2
NOT_FOUND = "Department not found"
DUPLICATE_NAME = "A department with this name already exists"

COLUMNS = ("id", "external_id", "name", "icon", "tags", "status", "created_at", "updated_at")
_COLS = sql.SQL(", ").join(sql.Identifier("d", c) for c in COLUMNS)


def _out(row: dict[str, Any]) -> PublicDepartment:
    return PublicDepartment(
        **{k: row[k] for k in COLUMNS if k != "status"}, active=row["status"] == ACTIVE
    )


def _json(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True)


async def _select(cur: AsyncCursor, where: str, value: str, lock: bool = False):
    query = sql.SQL("SELECT {} FROM platform.departments d WHERE {} = %s").format(
        _COLS, sql.Identifier("d", where)
    )
    if lock:
        query = query + sql.SQL(" FOR UPDATE")
    await cur.execute(query, (value,))
    return await cur.fetchone()


async def upsert(
    cur: AsyncCursor, grant: GrantClaims, request_id: str, external_id: str, body: DepartmentPut
) -> tuple[str, dict[str, Any]]:
    await lock_external_id(cur, "department", grant.tenant_id, external_id)
    before = await _select(cur, "external_id", external_id, lock=True)
    fields = {
        "name": body.name,
        "icon": body.icon,
        "tags": body.tags,
        "status": ACTIVE if body.active else ARCHIVED,
    }
    if before is None:
        await tags_repo.check_labels(cur, grant.tenant_id, body.tags)
        row = {"id": new_id(), "tenant_id": grant.tenant_id, "external_id": external_id, **fields}
        await cur.execute(
            sql.SQL("INSERT INTO platform.departments AS d ({}) VALUES ({}) RETURNING {}").format(
                sql.SQL(", ").join(map(sql.Identifier, row)),
                sql.SQL(", ").join(sql.Placeholder(k) for k in row),
                _COLS,
            ),
            row,
        )
        after = await cur.fetchone()
        await log_key_change(
            cur,
            grant,
            request_id,
            action="create",
            entity_type="department",
            entity_id=after["id"],
            before=None,
            after=_json(after),
        )
        return "created", after
    changed = {k: v for k, v in fields.items() if before[k] != v}
    if not changed:
        return "unchanged", before
    if "tags" in changed:
        await tags_repo.check_labels(cur, grant.tenant_id, body.tags, before["tags"])
    await cur.execute(
        sql.SQL(
            "UPDATE platform.departments AS d SET {}, updated_at = now() WHERE d.id = {}"
            " RETURNING {}"
        ).format(
            sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in changed
            ),
            sql.Placeholder("__id"),
            _COLS,
        ),
        {**changed, "__id": before["id"]},
    )
    after = await cur.fetchone()
    action = "update"
    if list(changed) == ["status"]:
        action = "archive" if changed["status"] == ARCHIVED else "restore"
    await log_key_change(
        cur,
        grant,
        request_id,
        action=action,
        entity_type="department",
        entity_id=after["id"],
        before=_json(before),
        after=_json(after),
    )
    return "updated", after


@router.get(
    "/departments",
    response_model=CursorPage[PublicDepartment],
    response_model_by_alias=True,
    summary="List departments, newest first",
)
async def list_departments(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    active: bool | None = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicDepartment]:
    capsules_for(grant, FEATURE, WRITE)
    where: list[sql.Composable] = [sql.SQL("true")]
    params: list[Any] = []
    if active is not None:
        where.append(sql.SQL("d.status = %s"))
        params.append(ACTIVE if active else ARCHIVED)
    if updated_since is not None:
        where.append(sql.SQL("d.updated_at >= %s"))
        params.append(updated_since)
    if cursor.after is not None:
        created, row_id = cursor.after
        try:
            created_at = datetime.fromisoformat(created)
        except ValueError:
            raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
        where.append(sql.SQL("(d.created_at, d.id) < (%s, %s)"))
        params.extend([created_at, row_id])
    async with key_transaction(request, grant) as (cur, _, _):
        await cur.execute(
            sql.SQL(
                "SELECT {} FROM platform.departments d WHERE {}"
                " ORDER BY d.created_at DESC, d.id DESC LIMIT %s"
            ).format(_COLS, sql.SQL(" AND ").join(where)),
            (*params, cursor.fetch),
        )
        rows = await cur.fetchall()
    return CursorPage[PublicDepartment].build(
        rows, cursor, _out, lambda r: r["created_at"].isoformat(), lambda r: r["id"]
    )


@router.get(
    "/departments/{external_id}",
    response_model=PublicDepartment,
    response_model_by_alias=True,
    summary="Get a department by its external id",
)
async def get_department(request: Request, grant: KeyGrant, external_id: str) -> PublicDepartment:
    capsules_for(grant, FEATURE, WRITE)
    check_external_id(external_id)
    async with key_transaction(request, grant) as (cur, _, _):
        row = await _select(cur, "external_id", external_id)
    if row is None:
        raise ApiError(404, "not_found", NOT_FOUND)
    return _out(row)


@router.put(
    "/departments/{external_id}",
    response_model=PublicDepartment,
    response_model_by_alias=True,
    responses={201: {"model": PublicDepartment, "description": "Created"}},
    summary="Create or update a department by its external id",
)
async def put_department(
    request: Request, grant: KeyGrant, idem: Idem, external_id: str, body: DepartmentPut
) -> JSONResponse:
    capsules_for(grant, FEATURE, WRITE)
    check_external_id(external_id)
    try:
        async with key_transaction(request, grant) as (cur, now, request_id):
            stored = await idem.begin(cur, now)
            if stored is not None:
                return stored.response()
            outcome, row = await upsert(cur, grant, request_id, external_id, body)
            status = 201 if outcome == "created" else 200
            content = _json(row)
            await idem.finish(cur, now, status, content)
    except psycopg.errors.UniqueViolation as exc:
        raise unique_api_error(exc, ApiError(409, "duplicate_name", DUPLICATE_NAME)) from exc
    return JSONResponse(status_code=status, content=content)


@router.post(
    "/departments/batch",
    response_model=BatchOut,
    response_model_by_alias=True,
    summary="Create or update up to 500 departments, each reported on its own",
)
async def batch_departments(
    request: Request, grant: KeyGrant, idem: Idem, body: BatchIn
) -> JSONResponse:
    capsules_for(grant, FEATURE, WRITE)
    async with key_transaction(request, grant) as (cur, now, request_id):
        stored = await idem.begin(cur, now)
        if stored is not None:
            return stored.response()

        async def one(item: DepartmentBatchItem) -> tuple[str, dict[str, Any]]:
            return await upsert(cur, grant, request_id, item.external_id, item)

        duplicate = RowError(code="duplicate_name", message=DUPLICATE_NAME)
        content = await run_batch(cur, body.items, DepartmentBatchItem, one, duplicate)
        await idem.finish(cur, now, 200, content)
    return JSONResponse(status_code=200, content=content)


@router.post(
    "/departments/{department_id}/external-id",
    response_model=PublicDepartment,
    response_model_by_alias=True,
    summary="Link a department made in the product to an external id, once",
)
async def link_department(
    request: Request, grant: KeyGrant, department_id: str, body: ExternalIdIn
) -> PublicDepartment:
    capsules_for(grant, FEATURE, WRITE)
    try:
        wanted = normalize_id(department_id)
    except ValueError:
        raise ApiError(404, "not_found", NOT_FOUND) from None
    try:
        async with key_transaction(request, grant) as (cur, _, request_id):
            await lock_external_id(cur, "department", grant.tenant_id, body.external_id)
            before = await _select(cur, "id", wanted, lock=True)
            if before is None:
                raise ApiError(404, "not_found", NOT_FOUND)
            if before["external_id"] == body.external_id:
                return _out(before)
            if before["external_id"] is not None:
                raise ApiError(
                    409, "external_id_already_set", "This department already has an external id"
                )
            await cur.execute(
                sql.SQL(
                    "UPDATE platform.departments AS d SET external_id = %s, updated_at = now()"
                    " WHERE d.id = %s RETURNING {}"
                ).format(_COLS),
                (body.external_id, wanted),
            )
            after = await cur.fetchone()
            await log_key_change(
                cur,
                grant,
                request_id,
                action="update",
                entity_type="department",
                entity_id=wanted,
                before=_json(before),
                after=_json(after),
            )
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(
            409, "external_id_taken", "Another department already has this external id"
        ) from exc
    return _out(after)
