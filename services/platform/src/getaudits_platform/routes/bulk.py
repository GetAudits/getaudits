"""Change many locations or people at once (feature 032; FR-032-01 to 09).

A change is checked first, which saves only the plan; then applied, which checks everything again;
and can be undone for 24 hours. A record that may not change is left alone and says why. People see
the changes they made; an Owner sees everyone's.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.pagination import Page, PageParams

from getaudits_platform import bulk
from getaudits_platform.access import check_company_header, location_scope_sql, require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import bulk as repo
from getaudits_platform.repo import locations as locations_repo
from getaudits_platform.repo import users as users_repo
from getaudits_platform.routes import locations, users
from getaudits_platform.schemas.bulk import (
    MOST,
    BulkChangeOut,
    BulkField,
    BulkItemOut,
    ItemState,
    LocationCheck,
    UserCheck,
)

router = APIRouter(tags=["bulk"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]
EDIT = {
    "location": (locations.FEATURE, "location:portal:edit"),
    "user": (users.FEATURE, "user:portal:edit"),
}
RECORDS = {"location": locations_repo, "user": users_repo}
SNAPSHOT = {"location": locations.snapshot, "user": users.snapshot}
ASKED = {
    "Tags": ("add_tags", "remove_tags"),
    "Place in the hierarchy": ("hierarchy_node_id",),
    "Time zone": ("time_zone",),
    "Role": ("role_id",),
    "Reports to": ("reports_to_user_id",),
    "Locations": ("add_locations", "remove_locations"),
}


def _refuse_too_many(total: int) -> None:
    if total > MOST:
        raise ApiError(
            422,
            "too_many",
            f"This covers {total:,} records. Choose {MOST} or fewer at a time",
            {"total": total, "most": MOST},
        )


def _summary(change: dict[str, Any]) -> str:
    return ", ".join(label for label, keys in ASKED.items() if any(k in change for k in keys))


def _change_out(ctx: RequestContext, row: dict[str, Any]) -> BulkChangeOut:
    mine = row["created_by"] == ctx.user["id"] or ctx.user["is_owner"]
    return BulkChangeOut(
        id=row["id"],
        kind=row["kind"],
        created_at=row["created_at"],
        created_by_name=row["created_by_name"],
        applied_at=row["applied_at"],
        undone_at=row["undone_at"],
        undone_by_name=row["undone_by_name"],
        counts=row["counts"],
        summary=_summary(row["change"]),
        can_undo=bool(
            mine
            and row["applied_at"]
            and not row["undone_at"]
            and not row["undo_expired"]
            and row["counts"].get("changed")
        ),
    )


async def _load(ctx: RequestContext, change_id: str, *, lock: bool = False) -> dict[str, Any]:
    """The change, for whoever made it or an Owner, if they may still edit such records."""
    try:
        wanted = normalize_id(change_id)
    except ValueError as exc:
        raise ApiError(404, "not_found", "Change not found") from exc
    if lock:
        await repo.lock(ctx.cur, wanted)
    row = await repo.get(ctx.cur, wanted)
    if row is None or not (row["created_by"] == ctx.user["id"] or ctx.user["is_owner"]):
        raise ApiError(404, "not_found", "Change not found")
    require_action(ctx.access, *EDIT[row["kind"]])
    return row


def _item(entity_id: str, name: str, state: str, reason: str | None, before=None, after=None):
    return {
        "entity_id": entity_id,
        "name": name,
        "before": before or {},
        "after": after or {},
        "state": state,
        "reason": reason,
    }


async def _check_shared(rules: bulk.Rules, kind: str, change: dict[str, Any]) -> str | None:
    """What is wrong for every record is an answer to the whole request, not to each record.
    Gives the licence of the role asked for."""
    await rules.tags(change.get("add_tags", []), [])
    if kind == "location":
        if change.get("hierarchy_node_id"):
            await rules.node(change["hierarchy_node_id"])
        return None
    await rules.sites(change.get("add_locations", []))
    if change.get("reports_to_user_id"):
        await rules.manager(None, change["reports_to_user_id"])
    if "role_id" not in change:
        return None
    role = await users_repo.role(rules.ctx.cur, change["role_id"])
    if role is None:
        raise ApiError(422, "invalid_role", "Role not found")
    await rules.role(change["role_id"], role["licence_type"])
    return role["licence_type"]


async def _check(
    ctx: RequestContext, kind: str, rows: list[dict[str, Any]], ids: list[str], asked: Any
) -> BulkChangeOut:
    change = asked.model_dump(exclude_unset=True)
    rules = bulk.Rules(ctx)
    tier = await _check_shared(rules, kind, change)
    by_id = {r["id"]: r for r in rows if bulk.may_see(ctx, kind, r)}
    items = []
    for entity_id in ids:
        row = by_id.get(entity_id)
        if row is None:
            items.append(_item(entity_id, bulk.NOT_FOUND, "refused", bulk.NOT_FOUND))
            continue
        before, after = bulk.target(kind, row, change, tier)
        state, reason = "ready" if after else "same", None
        if after:
            try:
                await rules.record(kind, row, after)
            except ApiError as exc:
                state, reason = "refused", exc.message
        items.append(_item(entity_id, row["name"], state, reason, before, after))
    change_id = new_id()
    await repo.insert(
        ctx.cur,
        {
            "id": change_id,
            "tenant_id": ctx.tenant_id,
            "kind": kind,
            "change": change,
            "created_by": ctx.user["id"],
        },
        items,
    )
    return _change_out(ctx, await repo.get(ctx.cur, change_id))


@router.post(
    "/bulk/locations/check",
    response_model=BulkChangeOut,
    status_code=201,
    summary="Check a change to many locations (FR-032-03)",
)
async def check_locations(
    request: Request, claims: ClaimsDep, body: LocationCheck, x_company_id: CompanyHeader = None
) -> BulkChangeOut:
    async with request_context(request, claims) as ctx:
        header_company = await check_company_header(ctx.cur, ctx.access, x_company_id)
        capsules = require_action(ctx.access, *EDIT["location"])
        if body.match is None:
            ids = list(dict.fromkeys(body.ids or []))
            rows = await locations_repo.get_many(ctx.cur, ids)
        else:
            match = body.match.model_dump()
            wanted = match.pop("company_id")
            rows, total = [], 0  # the header narrows, as it does for the list
            if not (header_company and wanted and wanted != header_company):
                rows, total = await locations_repo.page(
                    ctx.cur,
                    location_scope_sql(capsules),
                    status=1,
                    company_id=header_company or wanted,
                    **match,
                    limit=MOST,
                    offset=0,
                )
            _refuse_too_many(total)
            ids = [r["id"] for r in rows]
        return await _check(ctx, "location", rows, ids, body.change)


@router.post(
    "/bulk/users/check",
    response_model=BulkChangeOut,
    status_code=201,
    summary="Check a change to many people (FR-032-03)",
)
async def check_users(
    request: Request, claims: ClaimsDep, body: UserCheck, x_company_id: CompanyHeader = None
) -> BulkChangeOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, *EDIT["user"])
        if body.match is None:
            ids = list(dict.fromkeys(body.ids or []))
            rows = await users_repo.get_many(ctx.cur, ids)
        else:
            rows, total = await users_repo.page(
                ctx.cur, **body.match.model_dump(), sort="name", limit=MOST, offset=0
            )
            _refuse_too_many(total)
            ids = [r["id"] for r in rows]
        return await _check(ctx, "user", rows, ids, body.change)


async def _write(ctx: RequestContext, kind: str, entity_id: str, new: dict[str, Any]) -> None:
    fields = dict(new)
    role_id = fields.pop("role_id", None)
    if fields:
        await repo.write(ctx.cur, kind, entity_id, fields)
    if role_id is not None:
        await users_repo.set_role(ctx.cur, ctx.tenant_id, entity_id, role_id)


async def _move(ctx: RequestContext, change: dict[str, Any], *, undo: bool) -> None:
    """Take each record from one side of the plan to the other, if it is still on the first."""
    kind = change["kind"]
    done, left = ("undone", "kept") if undo else ("changed", "skipped")
    items, _ = await repo.items(ctx.cur, change["id"], ["changed" if undo else "ready"])
    ids = sorted(i["entity_id"] for i in items)
    rows = {r["id"]: r for r in await RECORDS[kind].get_many(ctx.cur, ids, for_update=True)}
    rules, results, moved = bulk.Rules(ctx), [], {}
    for item in items:
        old, new = (item["after"], item["before"]) if undo else (item["before"], item["after"])
        row, reason = rows.get(item["entity_id"]), None
        if row is None or not bulk.may_see(ctx, kind, row):
            reason = bulk.NOT_FOUND
        else:
            now = bulk.values(kind, row)
            if any(not bulk.same(f, now[f], old[f]) for f in old):
                reason = bulk.CHANGED_SINCE
            else:
                try:
                    await rules.record(kind, row, new)
                except ApiError as exc:
                    reason = exc.message
        if reason is None:
            moved[item["entity_id"]] = new
        results.append((item["entity_id"], left if reason else done, reason))
    # Pipelines send many statements in one trip; one trip each is too slow for 500 records.
    async with ctx.cur.connection.pipeline():
        for entity_id, new in moved.items():
            await _write(ctx, kind, entity_id, new)
    await repo.set_states(ctx.cur, change["id"], results)
    saved = await RECORDS[kind].get_many(ctx.cur, list(moved))
    async with ctx.cur.connection.pipeline():
        for after in saved:
            await write_activity(
                ctx.cur,
                tenant_id=ctx.tenant_id,
                user_id=ctx.user["id"],
                action="update",
                entity_type=kind,
                entity_id=after["id"],
                before=SNAPSHOT[kind](rows[after["id"]]),
                after={**SNAPSHOT[kind](after), "bulkChangeId": change["id"]},
                request_id=ctx.request_id,
            )
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action="undo" if undo else "apply",
        entity_type="bulk_change",
        entity_id=change["id"],
        before=None,
        after={"kind": kind, "records": len(moved), "leftAlone": len(results) - len(moved)},
        request_id=ctx.request_id,
    )


@router.post(
    "/bulk/{change_id}/apply",
    response_model=BulkChangeOut,
    summary="Apply a checked change once (FR-032-05)",
)
async def apply_change(request: Request, claims: ClaimsDep, change_id: str) -> BulkChangeOut:
    async with request_context(request, claims) as ctx:
        change = await _load(ctx, change_id, lock=True)
        if change["created_by"] != ctx.user["id"]:
            raise ApiError(403, "not_yours", "Only the person who checked a change applies it")
        if change["applied_at"] is None:
            if change["check_expired"]:
                raise ApiError(409, "check_expired", "This check is over an hour old. Check again")
            await _move(ctx, change, undo=False)
            await repo.mark_applied(ctx.cur, change["id"])
            change = await repo.get(ctx.cur, change["id"])
        return _change_out(ctx, change)


@router.post(
    "/bulk/{change_id}/undo",
    response_model=BulkChangeOut,
    summary="Undo a change within 24 hours (FR-032-07)",
)
async def undo_change(request: Request, claims: ClaimsDep, change_id: str) -> BulkChangeOut:
    async with request_context(request, claims) as ctx:
        change = await _load(ctx, change_id, lock=True)
        if change["applied_at"] is None:
            raise ApiError(409, "not_applied", "This change was never applied")
        if change["undone_at"] is None:
            if change["undo_expired"]:
                raise ApiError(409, "undo_expired", "A change can be undone for 24 hours")
            await _move(ctx, change, undo=True)
            await repo.mark_undone(ctx.cur, change["id"], ctx.user["id"])
            change = await repo.get(ctx.cur, change["id"])
        return _change_out(ctx, change)


@router.get("/bulk", response_model=Page[BulkChangeOut], summary="Past changes (FR-032-08)")
async def list_changes(
    request: Request,
    claims: ClaimsDep,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[BulkChangeOut]:
    params = PageParams(page=page, size=size)
    async with request_context(request, claims) as ctx:
        # Who may edit neither has made none; the access error of either says enough.
        try:
            require_action(ctx.access, *EDIT["location"])
        except ApiError:
            require_action(ctx.access, *EDIT["user"])
        by = None if ctx.user["is_owner"] else ctx.user["id"]
        rows, total = await repo.page(ctx.cur, by, params.size, params.offset)
        out = [_change_out(ctx, r) for r in rows]
    return Page[BulkChangeOut].build(out, total, params)


@router.get("/bulk/{change_id}", response_model=BulkChangeOut, summary="One change")
async def get_change(request: Request, claims: ClaimsDep, change_id: str) -> BulkChangeOut:
    async with request_context(request, claims) as ctx:
        return _change_out(ctx, await _load(ctx, change_id))


@router.get(
    "/bulk/{change_id}/items",
    response_model=Page[BulkItemOut],
    summary="The records of a change, now and after (FR-032-03, 08)",
)
async def list_items(
    request: Request,
    claims: ClaimsDep,
    change_id: str,
    state: Annotated[list[ItemState] | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[BulkItemOut]:
    params = PageParams(page=page, size=size)
    async with request_context(request, claims) as ctx:
        change = await _load(ctx, change_id)
        rows, total = await repo.items(ctx.cur, change["id"], state, params.size, params.offset)
        words = await _words(ctx, rows)
    out = [
        BulkItemOut(
            id=r["entity_id"], name=r["name"], state=r["state"], reason=r["reason"], fields=words(r)
        )
        for r in rows
    ]
    return Page[BulkItemOut].build(out, total, params)


# Field name on the wire, and the table that names its values.
SHOWN = {
    "tags": ("tags", None),
    "hierarchy_node_id": ("hierarchy", "hierarchy_nodes"),
    "time_zone": ("timeZone", None),
    "role_id": ("role", "roles"),
    "licence_type": ("licence", None),
    "reports_to_user_id": ("reportsTo", "users"),
    "responsible_location_ids": ("locations", "locations"),
}


def _as_list(value: Any) -> list[str]:
    return list(value) if isinstance(value, list) else [value] if value else []


async def _words(ctx: RequestContext, rows: list[dict[str, Any]]):
    """Read the names of everything the page's values point at, once for each kind of record."""
    ids: dict[str, set[str]] = {}
    for row in rows:
        for side in (row["before"], row["after"]):
            for field, value in side.items():
                if table := SHOWN[field][1]:
                    ids.setdefault(table, set()).update(_as_list(value))
    names = {t: await repo.names(ctx.cur, t, sorted(wanted)) for t, wanted in ids.items()}

    def say(field: str, value: Any) -> str:
        table = SHOWN[field][1]
        parts = _as_list(value)
        if table:
            parts = sorted(names[table].get(p, bulk.NOT_FOUND) for p in parts)
        if field == "licence_type":
            parts = [p.title() for p in parts]
        return ", ".join(parts) or "None"

    def words(row: dict[str, Any]) -> list[BulkField]:
        return [
            BulkField(
                field=SHOWN[f][0], before=say(f, row["before"][f]), after=say(f, row["after"][f])
            )
            for f in SHOWN
            if f in row["after"]
        ]

    return words
