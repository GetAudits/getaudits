"""Public API v1: locations by the customer's own id (feature 011 T4; FR-011-16, 19; AC-011-02).

`PUT /v1/locations/{externalId}` creates (201) or updates (200) one location; a put that changes
nothing answers 200 and writes no activity row. `POST /v1/locations/batch` takes up to 500 rows,
each in its own savepoint, and reports each as created, updated, unchanged or failed with the
reason (plan A10). `locations:write` gives `location:api:write`, which also allows reading.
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
from pydantic import ValidationError

from getaudits_platform.public_access import capsules_for, covers, location_scope_sql
from getaudits_platform.public_access import require_covered as _require_covered
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.repo.codes import next_code
from getaudits_platform.routes.public.common import (
    Idem,
    check_external_id,
    key_transaction,
    lock_external_id,
    log_key_change,
    raw_external_id,
    validation_row_error,
)
from getaudits_platform.schemas.public import (
    BatchOut,
    BatchRow,
    ExternalIdIn,
    LocationBatchIn,
    LocationBatchItem,
    LocationPut,
    PublicLocation,
    RowError,
)

router = APIRouter(tags=["locations"])
FEATURE = "feat:locations"
WRITE = "location:api:write"
ACTIVE, ARCHIVED = 1, 2
NOT_FOUND = "Location not found"
DUPLICATE_CODE = "A location with this code already exists"

COLUMNS = (
    "id",
    "external_id",
    "company_id",
    "name",
    "code",
    "tags",
    "street",
    "city",
    "state",
    "postcode",
    "country",
    "latitude",
    "longitude",
    "time_zone",
    "status",
    "created_at",
    "updated_at",
)
_COLS = sql.SQL(", ").join(sql.Identifier("l", c) for c in COLUMNS)


def _out(row: dict[str, Any]) -> PublicLocation:
    return PublicLocation(
        **{k: row[k] for k in COLUMNS if k != "status"}, active=row["status"] == ACTIVE
    )


def _json(row: dict[str, Any]) -> dict[str, Any]:
    return _out(row).model_dump(mode="json", by_alias=True)


async def _select(cur: AsyncCursor, where: sql.Composable, params: tuple, lock: bool = False):
    query = sql.SQL("SELECT {} FROM platform.locations l WHERE {}").format(_COLS, where)
    if lock:
        query = query + sql.SQL(" FOR UPDATE")
    await cur.execute(query, params)
    return await cur.fetchone()


async def _company(cur: AsyncCursor, body: LocationPut) -> str:
    """The company by id or code; it must exist and be active."""
    if body.company_id is not None:
        try:
            company_id = normalize_id(body.company_id)
        except ValueError:
            raise ApiError(422, "unknown_company", "Company does not exist") from None
        await cur.execute("SELECT id, status FROM platform.companies WHERE id = %s", (company_id,))
    else:
        await cur.execute(
            "SELECT id, status FROM platform.companies WHERE code = %s", (body.company_code,)
        )
    row = await cur.fetchone()
    if row is None:
        raise ApiError(422, "unknown_company", "Company does not exist")
    if row["status"] != ACTIVE:
        raise ApiError(422, "company_archived", "Company is archived")
    return row["id"]


def _fields(body: LocationPut, company_id: str) -> dict[str, Any]:
    fields: dict[str, Any] = {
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
        "status": ACTIVE if body.active else ARCHIVED,
    }
    if body.code:
        fields["code"] = body.code
    return fields


async def upsert(
    cur: AsyncCursor,
    grant: GrantClaims,
    capsules: list[GrantCapsule],
    request_id: str,
    external_id: str,
    body: LocationPut,
) -> tuple[str, dict[str, Any]]:
    """Create or update one location by external id: ("created" | "updated" | "unchanged", row)."""
    await lock_external_id(cur, "location", grant.tenant_id, external_id)
    before = await _select(cur, sql.SQL("l.external_id = %s"), (external_id,), lock=True)
    company_id = await _company(cur, body)
    fields = _fields(body, company_id)
    if before is None:
        _require_covered(capsules, company_id, None)
        await tags_repo.check_labels(cur, grant.tenant_id, body.tags)
        code = fields.pop("code", None) or await next_code(
            cur, grant.tenant_id, "location", "locations"
        )
        row = {
            "id": new_id(),
            "tenant_id": grant.tenant_id,
            "external_id": external_id,
            "code": code,
            **fields,
        }
        await cur.execute(
            sql.SQL("INSERT INTO platform.locations AS l ({}) VALUES ({}) RETURNING {}").format(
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
            entity_type="location",
            entity_id=after["id"],
            before=None,
            after=_json(after),
        )
        return "created", after
    _require_covered(capsules, before["company_id"], before["id"])
    if company_id != before["company_id"]:
        _require_covered(capsules, company_id, before["id"])
    changed = {k: v for k, v in fields.items() if before[k] != v}
    if not changed:
        return "unchanged", before
    if "tags" in changed:
        await tags_repo.check_labels(cur, grant.tenant_id, body.tags, before["tags"])
    await cur.execute(
        sql.SQL(
            "UPDATE platform.locations AS l SET {}, updated_at = now() WHERE l.id = {} RETURNING {}"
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
    if changed.get("status") == ARCHIVED and len(changed) == 1:
        action = "archive"
    await log_key_change(
        cur,
        grant,
        request_id,
        action=action,
        entity_type="location",
        entity_id=after["id"],
        before=_json(before),
        after=_json(after),
    )
    return "updated", after


@router.get(
    "/locations",
    response_model=CursorPage[PublicLocation],
    response_model_by_alias=True,
    summary="List locations, newest first",
)
async def list_locations(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    active: bool | None = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicLocation]:
    capsules = capsules_for(grant, FEATURE, WRITE)
    where: list[sql.Composable] = [location_scope_sql(capsules)]
    params: list[Any] = []
    if active is not None:
        where.append(sql.SQL("l.status = %s"))
        params.append(ACTIVE if active else ARCHIVED)
    if updated_since is not None:
        where.append(sql.SQL("l.updated_at >= %s"))
        params.append(updated_since)
    if cursor.after is not None:
        created, row_id = cursor.after
        try:
            created_at = datetime.fromisoformat(created)
        except ValueError:
            raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
        where.append(sql.SQL("(l.created_at, l.id) < (%s, %s)"))
        params.extend([created_at, row_id])
    async with key_transaction(request, grant) as (cur, _, _):
        await cur.execute(
            sql.SQL(
                "SELECT {} FROM platform.locations l WHERE {}"
                " ORDER BY l.created_at DESC, l.id DESC LIMIT %s"
            ).format(_COLS, sql.SQL(" AND ").join(where)),
            (*params, cursor.fetch),
        )
        rows = await cur.fetchall()
    return CursorPage[PublicLocation].build(
        rows, cursor, _out, lambda r: r["created_at"].isoformat(), lambda r: r["id"]
    )


@router.get(
    "/locations/{external_id}",
    response_model=PublicLocation,
    response_model_by_alias=True,
    summary="Get a location by its external id",
)
async def get_location(request: Request, grant: KeyGrant, external_id: str) -> PublicLocation:
    capsules = capsules_for(grant, FEATURE, WRITE)
    check_external_id(external_id)
    async with key_transaction(request, grant) as (cur, _, _):
        row = await _select(cur, sql.SQL("l.external_id = %s"), (external_id,))
    if row is None or not covers(capsules, row["company_id"], row["id"]):
        raise ApiError(404, "not_found", NOT_FOUND)
    return _out(row)


@router.put(
    "/locations/{external_id}",
    response_model=PublicLocation,
    response_model_by_alias=True,
    responses={201: {"model": PublicLocation, "description": "Created"}},
    summary="Create or update a location by its external id",
)
async def put_location(
    request: Request, grant: KeyGrant, idem: Idem, external_id: str, body: LocationPut
) -> JSONResponse:
    capsules = capsules_for(grant, FEATURE, WRITE)
    check_external_id(external_id)
    try:
        async with key_transaction(request, grant) as (cur, now, request_id):
            stored = await idem.begin(cur, now)
            if stored is not None:
                return stored.response()
            outcome, row = await upsert(cur, grant, capsules, request_id, external_id, body)
            status = 201 if outcome == "created" else 200
            content = _json(row)
            await idem.finish(cur, now, status, content)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", DUPLICATE_CODE) from exc
    return JSONResponse(status_code=status, content=content)


@router.post(
    "/locations/batch",
    response_model=BatchOut,
    response_model_by_alias=True,
    summary="Create or update up to 500 locations, each reported on its own",
)
async def batch_locations(
    request: Request, grant: KeyGrant, idem: Idem, body: LocationBatchIn
) -> JSONResponse:
    capsules = capsules_for(grant, FEATURE, WRITE)
    results: list[BatchRow] = []
    seen: set[str] = set()
    async with key_transaction(request, grant) as (cur, now, request_id):
        stored = await idem.begin(cur, now)
        if stored is not None:
            return stored.response()
        for raw in body.items:
            try:
                item = LocationBatchItem.model_validate(raw)
            except ValidationError as exc:
                results.append(
                    BatchRow(
                        external_id=raw_external_id(raw),
                        outcome="failed",
                        error=validation_row_error(exc),
                    )
                )
                continue
            if item.external_id in seen:
                results.append(
                    BatchRow(
                        external_id=item.external_id,
                        outcome="failed",
                        error=RowError(
                            code="duplicate_in_batch",
                            message="This external id is already in the batch",
                        ),
                    )
                )
                continue
            seen.add(item.external_id)
            try:
                async with cur.connection.transaction():
                    outcome, row = await upsert(
                        cur, grant, capsules, request_id, item.external_id, item
                    )
            except ApiError as exc:
                error = RowError(code=exc.code, message=exc.message, details=exc.details)
                results.append(
                    BatchRow(external_id=item.external_id, outcome="failed", error=error)
                )
                continue
            except psycopg.errors.UniqueViolation:
                error = RowError(code="duplicate_code", message=DUPLICATE_CODE)
                results.append(
                    BatchRow(external_id=item.external_id, outcome="failed", error=error)
                )
                continue
            results.append(BatchRow(external_id=item.external_id, outcome=outcome, id=row["id"]))
        counts = {
            k: sum(r.outcome == k for r in results)
            for k in ("created", "updated", "unchanged", "failed")
        }
        content = BatchOut(**counts, items=results).model_dump(mode="json", by_alias=True)
        await idem.finish(cur, now, 200, content)
    return JSONResponse(status_code=200, content=content)


@router.post(
    "/locations/{location_id}/external-id",
    response_model=PublicLocation,
    response_model_by_alias=True,
    summary="Link a location made in the product to an external id, once",
)
async def link_location(
    request: Request, grant: KeyGrant, location_id: str, body: ExternalIdIn
) -> PublicLocation:
    capsules = capsules_for(grant, FEATURE, WRITE)
    try:
        wanted = normalize_id(location_id)
    except ValueError:
        raise ApiError(404, "not_found", NOT_FOUND) from None
    try:
        async with key_transaction(request, grant) as (cur, _, request_id):
            before = await _select(cur, sql.SQL("l.id = %s"), (wanted,), lock=True)
            if before is None or not covers(capsules, before["company_id"], before["id"]):
                raise ApiError(404, "not_found", NOT_FOUND)
            if before["external_id"] == body.external_id:
                return _out(before)
            if before["external_id"] is not None:
                raise ApiError(
                    409, "external_id_already_set", "This location already has an external id"
                )
            await cur.execute(
                sql.SQL(
                    "UPDATE platform.locations AS l SET external_id = %s, updated_at = now()"
                    " WHERE l.id = %s RETURNING {}"
                ).format(_COLS),
                (body.external_id, wanted),
            )
            after = await cur.fetchone()
            await log_key_change(
                cur,
                grant,
                request_id,
                action="update",
                entity_type="location",
                entity_id=wanted,
                before=_json(before),
                after=_json(after),
            )
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(
            409, "external_id_taken", "Another location already has this external id"
        ) from exc
    return _out(after)
