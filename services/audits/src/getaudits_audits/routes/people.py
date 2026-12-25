"""People seen and group audits (009 T21; FR-009-25 to 28; plan A13).

People seen and group audits are set up with configuration access on their own rows
(`feat:people_seen`, `feat:group_audits`): view lists them, create and edit change them,
archive archives and restores. Nothing is deleted (Article 4). Starting audits needs the audits
row's create action, as a single audit does, and every checklist of a group must be in the
caller's reach at the location: a group starts all its audits in the request's one transaction,
or none.
"""

from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.checklist import marks
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import validate_timezone
from psycopg import sql

from getaudits_audits import governance
from getaudits_audits.access import CREATE, VIEW, AuditsContext, Context, covers, path_id
from getaudits_audits.answers import values_of
from getaudits_audits.routes.audits import (
    STATUS_NAMES,
    SUBMITTED,
    begin,
    contents_of,
    person_seen,
    person_seen_setting,
    startable_checklist,
)
from getaudits_audits.schemas import (
    GroupAuditIn,
    GroupAuditOut,
    GroupAuditPage,
    GroupChecklist,
    GroupRunAudit,
    GroupRunOut,
    GroupStartIn,
    PersonSeenIn,
    PersonSeenOut,
    PersonSeenPage,
    StartIn,
)

router = APIRouter(tags=["people seen and group audits"])

PEOPLE = "feat:people_seen"
GROUPS = "feat:group_audits"
ACTIVE, ARCHIVED = 1, 2
MAX_PAGE = 100


def _action(entity: str, verb: str) -> str:
    return f"{entity}:portal:{verb}"


async def _log(
    ctx: AuditsContext,
    entity_type: str,
    entity_id: str,
    action: str,
    after: dict[str, Any] | None,
    before: dict[str, Any] | None = None,
) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="audits",
        user_name=ctx.user_name,
    )


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _page(page: int, size: int) -> None:
    if not 1 <= size <= MAX_PAGE:
        raise ApiError(422, "invalid_size", f"Page size is 1 to {MAX_PAGE}")


Status = Literal["active", "archived"]


# People seen (FR-009-25)


def _person(row: dict[str, Any]) -> PersonSeenOut:
    return PersonSeenOut(
        id=row["id"],
        name=row["name"],
        reference=row["reference"],
        role=row["role"],
        location_ids=list(row["location_ids"]),
        archived=row["status"] == ARCHIVED,
        updated_at=row["updated_at"],
    )


async def _load_person(ctx: AuditsContext, person_id: str) -> dict[str, Any]:
    await ctx.cur.execute(
        "SELECT id, name, reference, role, location_ids, status, updated_at FROM"
        " audits.people_seen WHERE id = %s FOR UPDATE",
        (path_id(person_id, "Person"),),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Person not found")
    return row


@router.get(
    "/people-seen",
    response_model=PersonSeenPage,
    response_model_by_alias=True,
    summary="People seen, searched by name, reference or role (FR-009-25)",
)
async def list_people(
    ctx: Context,
    search: Annotated[str | None, Query(max_length=100)] = None,
    status: Status = "active",
    location_id: Annotated[str | None, Query(alias="locationId", pattern=r"^[0-9a-f]{32}$")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
) -> PersonSeenPage:
    ctx.require_feature(PEOPLE, _action("person_seen", "view"))
    _page(page, size)
    where = [sql.SQL("status = %s")]
    params: list[Any] = [ARCHIVED if status == "archived" else ACTIVE]
    if search and search.strip():
        where.append(sql.SQL("(name ILIKE %s OR reference ILIKE %s OR role ILIKE %s)"))
        params.extend([_like(search.strip())] * 3)
    if location_id:
        where.append(sql.SQL("(cardinality(location_ids) = 0 OR %s = ANY(location_ids))"))
        params.append(location_id)
    condition = sql.SQL(" AND ").join(where)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM audits.people_seen WHERE {}").format(condition), params
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT id, name, reference, role, location_ids, status, updated_at FROM"
            " audits.people_seen WHERE {}"
            " ORDER BY lower(name), id LIMIT %s OFFSET %s"
        ).format(condition),
        [*params, size, (page - 1) * size],
    )
    items = [_person(r) for r in await ctx.cur.fetchall()]
    return PersonSeenPage(items=items, total=total, page=page, size=size)


@router.get(
    "/people-seen/at-location/{location_id}",
    response_model=list[PersonSeenOut],
    response_model_by_alias=True,
    summary="Active people seen an audit at this location can record (FR-009-26)",
)
async def people_at_location(location_id: str, ctx: Context) -> list[PersonSeenOut]:
    ctx.require(CREATE)
    await ctx.cur.execute(
        "SELECT id, name, reference, role, location_ids, status, updated_at FROM"
        " audits.people_seen WHERE status = 1"
        " AND (cardinality(location_ids) = 0 OR %s = ANY(location_ids))"
        " ORDER BY lower(name), id LIMIT 1000",
        (path_id(location_id, "Location"),),
    )
    return [_person(r) for r in await ctx.cur.fetchall()]


@router.post(
    "/people-seen",
    status_code=201,
    response_model=PersonSeenOut,
    response_model_by_alias=True,
    summary="Add a person seen (FR-009-25)",
)
async def add_person(body: PersonSeenIn, ctx: Context) -> PersonSeenOut:
    ctx.require_feature(PEOPLE, _action("person_seen", "create"))
    person_id = new_id()
    locations = sorted(set(body.location_ids))
    await ctx.cur.execute(
        "INSERT INTO audits.people_seen (id, tenant_id, name, reference, role, location_ids,"
        " created_at, created_by, updated_at, updated_by)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, name, reference, role,"
        " location_ids, status, updated_at",
        (
            person_id,
            ctx.tenant_id,
            body.name,
            body.reference,
            body.role,
            locations,
            ctx.now,
            ctx.user_id,
            ctx.now,
            ctx.user_id,
        ),
    )
    row = await ctx.cur.fetchone()
    await _log(ctx, "person_seen", person_id, "create", _person_fields(row))
    return _person(row)


def _person_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": row["name"],
        "reference": row["reference"],
        "role": row["role"],
        "locationIds": list(row["location_ids"]),
    }


@router.put(
    "/people-seen/{person_id}",
    response_model=PersonSeenOut,
    response_model_by_alias=True,
    summary="Change a person seen (FR-009-25)",
)
async def edit_person(person_id: str, body: PersonSeenIn, ctx: Context) -> PersonSeenOut:
    ctx.require_feature(PEOPLE, _action("person_seen", "edit"))
    before = await _load_person(ctx, person_id)
    await ctx.cur.execute(
        "UPDATE audits.people_seen SET name = %s, reference = %s, role = %s, location_ids = %s,"
        " updated_at = %s, updated_by = %s WHERE id = %s RETURNING id, name, reference, role,"
        " location_ids, status, updated_at",
        (
            body.name,
            body.reference,
            body.role,
            sorted(set(body.location_ids)),
            ctx.now,
            ctx.user_id,
            before["id"],
        ),
    )
    row = await ctx.cur.fetchone()
    await _log(ctx, "person_seen", row["id"], "update", _person_fields(row), _person_fields(before))
    return _person(row)


async def _set_person_status(ctx: AuditsContext, person_id: str, status: int) -> PersonSeenOut:
    ctx.require_feature(PEOPLE, _action("person_seen", "archive"))
    before = await _load_person(ctx, person_id)
    await ctx.cur.execute(
        "UPDATE audits.people_seen SET status = %s, updated_at = %s, updated_by = %s"
        " WHERE id = %s RETURNING id, name, reference, role, location_ids, status, updated_at",
        (status, ctx.now, ctx.user_id, before["id"]),
    )
    row = await ctx.cur.fetchone()
    if before["status"] != status:
        action = "archive" if status == ARCHIVED else "restore"
        await _log(ctx, "person_seen", row["id"], action, {"archived": status == ARCHIVED})
    return _person(row)


@router.post(
    "/people-seen/{person_id}/archive",
    response_model=PersonSeenOut,
    response_model_by_alias=True,
    summary="Archive a person seen; audits keep the name they recorded",
)
async def archive_person(person_id: str, ctx: Context) -> PersonSeenOut:
    return await _set_person_status(ctx, person_id, ARCHIVED)


@router.post(
    "/people-seen/{person_id}/restore",
    response_model=PersonSeenOut,
    response_model_by_alias=True,
    summary="Restore an archived person seen",
)
async def restore_person(person_id: str, ctx: Context) -> PersonSeenOut:
    return await _set_person_status(ctx, person_id, ACTIVE)


# Group audits (FR-009-27)

GROUP_BY_ID = (
    "SELECT id, name, checklist_ids, location_ids, status, updated_at"
    " FROM audits.group_audits WHERE id = %s"
)
LOCKED_GROUP = GROUP_BY_ID + " FOR UPDATE"
# Starting a group holds its row until the audits are created, so an edit or archive waits for the
# start instead of changing the checklists under it; starts of one group do not wait for each
# other (CodeAnt on #419).
SHARED_GROUP = GROUP_BY_ID + " FOR SHARE"


async def _checklists(ctx: AuditsContext, ids: list[str]) -> dict[str, dict[str, Any]]:
    """Copied checklists by id: name, whether audits can use them, and the person seen setting."""
    if not ids:
        return {}
    await ctx.cur.execute(
        "SELECT c.id, c.name, (c.status = 'active' AND c.in_use) AS available,"
        " coalesce(v.content->>'personSeen', 'off') AS person_seen"
        " FROM audits.checklists c LEFT JOIN audits.checklist_versions v"
        " ON v.tenant_id = c.tenant_id AND v.version_id = c.version_id"
        " WHERE c.id::text = ANY(%s::text[])",
        (ids,),
    )
    return {r["id"]: r for r in await ctx.cur.fetchall()}


def _group(row: dict[str, Any], known: dict[str, dict[str, Any]]) -> GroupAuditOut:
    checklists = []
    for checklist_id in row["checklist_ids"]:
        found = known.get(checklist_id)
        checklists.append(
            GroupChecklist(
                id=checklist_id,
                name=found["name"] if found else "Checklist no longer available",
                available=bool(found and found["available"]),
                person_seen=person_seen_setting(found["person_seen"] if found else None),
            )
        )
    return GroupAuditOut(
        id=row["id"],
        name=row["name"],
        checklists=checklists,
        location_ids=list(row["location_ids"]),
        archived=row["status"] == ARCHIVED,
        updated_at=row["updated_at"],
    )


async def _groups_out(ctx: AuditsContext, rows: list[dict[str, Any]]) -> list[GroupAuditOut]:
    known = await _checklists(ctx, sorted({c for r in rows for c in r["checklist_ids"]}))
    return [_group(r, known) for r in rows]


async def _load_group(ctx: AuditsContext, group_id: str, *, lock: str = "update") -> dict[str, Any]:
    await ctx.cur.execute(
        {"update": LOCKED_GROUP, "share": SHARED_GROUP}.get(lock, GROUP_BY_ID),
        (path_id(group_id, "Group audit"),),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Group audit not found")
    return row


async def _check_group(ctx: AuditsContext, body: GroupAuditIn, group_id: str | None) -> None:
    if len(set(body.checklist_ids)) != len(body.checklist_ids):
        raise ApiError(
            422,
            "duplicate_checklist",
            "Each checklist can be in a group once",
            {"field": "checklistIds"},
        )
    known = await _checklists(ctx, body.checklist_ids)
    missing = [c for c in body.checklist_ids if not (known.get(c) or {}).get("available")]
    if missing:
        raise ApiError(
            422,
            "checklist_not_available",
            "Every checklist in a group must be published and available for audits",
            {"field": "checklistIds", "checklistIds": missing},
        )
    await ctx.cur.execute(
        "SELECT 1 FROM audits.group_audits WHERE status = 1 AND lower(name) = lower(%s)"
        " AND id IS DISTINCT FROM %s",
        (body.name, group_id),
    )
    if await ctx.cur.fetchone():
        raise ApiError(
            409, "name_taken", "A group audit with this name already exists", {"field": "name"}
        )


def _group_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": row["name"],
        "checklistIds": list(row["checklist_ids"]),
        "locationIds": list(row["location_ids"]),
    }


@router.get(
    "/group-audits",
    response_model=GroupAuditPage,
    response_model_by_alias=True,
    summary="Group audits, searched by name (FR-009-27)",
)
async def list_groups(
    ctx: Context,
    search: Annotated[str | None, Query(max_length=100)] = None,
    status: Status = "active",
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
) -> GroupAuditPage:
    ctx.require_feature(GROUPS, _action("group_audit", "view"))
    _page(page, size)
    where = [sql.SQL("status = %s")]
    params: list[Any] = [ARCHIVED if status == "archived" else ACTIVE]
    if search and search.strip():
        where.append(sql.SQL("name ILIKE %s"))
        params.append(_like(search.strip()))
    condition = sql.SQL(" AND ").join(where)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM audits.group_audits WHERE {}").format(condition), params
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT id, name, checklist_ids, location_ids, status, updated_at FROM"
            " audits.group_audits WHERE {}"
            " ORDER BY lower(name), id LIMIT %s OFFSET %s"
        ).format(condition),
        [*params, size, (page - 1) * size],
    )
    items = await _groups_out(ctx, await ctx.cur.fetchall())
    return GroupAuditPage(items=items, total=total, page=page, size=size)


@router.get(
    "/group-audits/startable",
    response_model=list[GroupAuditOut],
    response_model_by_alias=True,
    summary="Active group audits the caller can start at this location (FR-009-28)",
)
async def startable_groups(
    ctx: Context,
    location_id: Annotated[str, Query(alias="locationId", pattern=r"^[0-9a-f]{32}$")],
    company_id: Annotated[str, Query(alias="companyId", pattern=r"^[0-9a-f]{32}$")],
) -> list[GroupAuditOut]:
    ctx.require(CREATE)
    await ctx.cur.execute(
        "SELECT id, name, checklist_ids, location_ids, status, updated_at FROM"
        " audits.group_audits WHERE status = 1"
        " AND (cardinality(location_ids) = 0 OR %s = ANY(location_ids))"
        " ORDER BY lower(name), id LIMIT 500",
        (location_id,),
    )
    groups = await _groups_out(ctx, await ctx.cur.fetchall())
    reach = await _reachable(ctx, company_id, location_id)
    return [g for g in groups if all(c.available and c.id in reach for c in g.checklists)]


async def _reachable(ctx: AuditsContext, company_id: str, location_id: str) -> set[str]:
    """Checklist ids the caller may start an audit on at this company and location."""
    await ctx.cur.execute(
        sql.SQL(
            "SELECT c.id, c.department_ids, c.tag_ids FROM audits.checklists c"
            " WHERE c.status = 'active' AND c.in_use AND {}"
        ).format(ctx.checklists_sql(CREATE, "c"))
    )
    rows = await ctx.cur.fetchall()
    capsules = ctx.capsules(CREATE)
    return {
        r["id"]
        for r in rows
        if any(
            covers(c, company_id, location_id, r["id"], r["department_ids"], r["tag_ids"])
            for c in capsules
        )
    }


@router.post(
    "/group-audits",
    status_code=201,
    response_model=GroupAuditOut,
    response_model_by_alias=True,
    summary="Add a group audit of 2 to 10 published checklists (FR-009-27)",
)
async def add_group(body: GroupAuditIn, ctx: Context) -> GroupAuditOut:
    ctx.require_feature(GROUPS, _action("group_audit", "create"))
    await _check_group(ctx, body, None)
    group_id = new_id()
    await ctx.cur.execute(
        "INSERT INTO audits.group_audits (id, tenant_id, name, checklist_ids, location_ids,"
        " created_at, created_by, updated_at, updated_by)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, name, checklist_ids,"
        " location_ids, status, updated_at",
        (
            group_id,
            ctx.tenant_id,
            body.name,
            body.checklist_ids,
            sorted(set(body.location_ids)),
            ctx.now,
            ctx.user_id,
            ctx.now,
            ctx.user_id,
        ),
    )
    row = await ctx.cur.fetchone()
    await _log(ctx, "group_audit", group_id, "create", _group_fields(row))
    return (await _groups_out(ctx, [row]))[0]


@router.put(
    "/group-audits/{group_id}",
    response_model=GroupAuditOut,
    response_model_by_alias=True,
    summary="Change a group audit's name, checklists, order or locations (FR-009-27)",
)
async def edit_group(group_id: str, body: GroupAuditIn, ctx: Context) -> GroupAuditOut:
    ctx.require_feature(GROUPS, _action("group_audit", "edit"))
    before = await _load_group(ctx, group_id)
    await _check_group(ctx, body, before["id"])
    await ctx.cur.execute(
        "UPDATE audits.group_audits SET name = %s, checklist_ids = %s, location_ids = %s,"
        " updated_at = %s, updated_by = %s WHERE id = %s RETURNING id, name, checklist_ids,"
        " location_ids, status, updated_at",
        (
            body.name,
            body.checklist_ids,
            sorted(set(body.location_ids)),
            ctx.now,
            ctx.user_id,
            before["id"],
        ),
    )
    row = await ctx.cur.fetchone()
    await _log(ctx, "group_audit", row["id"], "update", _group_fields(row), _group_fields(before))
    return (await _groups_out(ctx, [row]))[0]


async def _set_group_status(ctx: AuditsContext, group_id: str, status: int) -> GroupAuditOut:
    ctx.require_feature(GROUPS, _action("group_audit", "archive"))
    before = await _load_group(ctx, group_id)
    if status == ACTIVE and before["status"] == ARCHIVED:
        await ctx.cur.execute(
            "SELECT 1 FROM audits.group_audits WHERE status = 1 AND lower(name) = lower(%s)",
            (before["name"],),
        )
        if await ctx.cur.fetchone():
            raise ApiError(
                409, "name_taken", "An active group audit already has this name; rename one"
            )
    await ctx.cur.execute(
        "UPDATE audits.group_audits SET status = %s, updated_at = %s, updated_by = %s"
        " WHERE id = %s RETURNING id, name, checklist_ids, location_ids, status, updated_at",
        (status, ctx.now, ctx.user_id, before["id"]),
    )
    row = await ctx.cur.fetchone()
    if before["status"] != status:
        action = "archive" if status == ARCHIVED else "restore"
        await _log(ctx, "group_audit", row["id"], action, {"archived": status == ARCHIVED})
    return (await _groups_out(ctx, [row]))[0]


@router.post(
    "/group-audits/{group_id}/archive",
    response_model=GroupAuditOut,
    response_model_by_alias=True,
    summary="Archive a group audit; audits it started are kept",
)
async def archive_group(group_id: str, ctx: Context) -> GroupAuditOut:
    return await _set_group_status(ctx, group_id, ARCHIVED)


@router.post(
    "/group-audits/{group_id}/restore",
    response_model=GroupAuditOut,
    response_model_by_alias=True,
    summary="Restore an archived group audit",
)
async def restore_group(group_id: str, ctx: Context) -> GroupAuditOut:
    return await _set_group_status(ctx, group_id, ACTIVE)


# Starting a group (FR-009-28)


@router.post(
    "/group-audits/{group_id}/start",
    status_code=201,
    response_model=GroupRunOut,
    response_model_by_alias=True,
    summary="Start one audit per checklist of the group at a location, all or none (FR-009-28)",
)
async def start_group(
    group_id: str, body: GroupStartIn, ctx: Context, request: Request
) -> GroupRunOut:
    ctx.require(CREATE)
    group = await _load_group(ctx, group_id, lock="share")
    if group["status"] != ACTIVE:
        raise ApiError(422, "group_archived", "This group audit is archived")
    if group["location_ids"] and body.location.id not in group["location_ids"]:
        raise ApiError(
            422, "group_not_at_location", "This group audit is not set up for this location"
        )
    try:
        time_zone = validate_timezone(body.location.time_zone)
    except ValueError as exc:
        raise ApiError(
            422, "invalid_time_zone", "Unknown time zone", {"field": "location.timeZone"}
        ) from exc
    position = governance.checked(
        await governance.rules(request, ctx.tenant_id), "start", body.position
    )
    audit_date = body.audit_date or ctx.now.astimezone(ZoneInfo(time_zone)).date()
    group_ref = new_id()
    single = StartIn(
        company_id=body.company_id,
        company_name=body.company_name,
        location=body.location,
        checklist_id=group["checklist_ids"][0],
        setup=body.setup,
    )
    asked = False
    for checklist_id in group["checklist_ids"]:
        checklist = await startable_checklist(ctx, checklist_id)
        ctx.require_covered(
            CREATE,
            body.company_id,
            body.location.id,
            checklist_id,
            checklist["department_ids"],
            checklist["tag_ids"],
        )
        setting = person_seen_setting((checklist["content"] or {}).get("personSeen"))
        asked = asked or setting != "off"
        person = await person_seen(ctx, body.person_seen_id, body.location.id, setting)
        await begin(
            ctx,
            body=single.model_copy(update={"checklist_id": checklist_id}),
            time_zone=time_zone,
            checklist=checklist,
            auditor_id=ctx.user_id,
            auditor_name=ctx.user_name,
            audit_date=audit_date,
            position=position,
            person=person,
            group=(group["id"], group["name"], group_ref),
        )
    if body.person_seen_id and not asked:
        raise ApiError(
            422,
            "person_seen_not_asked",
            "No checklist in this group asks for the person seen",
            {"field": "personSeenId"},
        )
    return await group_run(group_ref, ctx)


@router.get(
    "/group-runs/{group_ref}",
    response_model=GroupRunOut,
    response_model_by_alias=True,
    summary="The audits of one group start, in the group's order, and whether all are done",
)
async def group_run(group_ref: str, ctx: Context) -> GroupRunOut:
    ctx.require(VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.id, a.report_no, a.checklist_id, a.checklist_name, a.status, a.archived,"
            " a.percentage, a.group_id, a.group_name, a.location_name, a.audit_date, a.version_id,"
            " a.answers, g.checklist_ids FROM audits.audits a"
            " LEFT JOIN audits.group_audits g ON g.tenant_id = a.tenant_id AND g.id = a.group_id"
            " WHERE a.group_ref = %s AND {} ORDER BY a.report_no"
        ).format(ctx.visible_sql(VIEW, "a")),
        (path_id(group_ref, "Group audit run"),),
    )
    rows = await ctx.cur.fetchall()
    if not rows:
        raise ApiError(404, "not_found", "Group audit run not found")
    order = {c: i for i, c in enumerate(rows[0]["checklist_ids"] or [])}
    rows.sort(key=lambda r: (order.get(r["checklist_id"], len(order)), r["report_no"]))
    contents = await contents_of(ctx, {r["version_id"] for r in rows})
    audits = [
        GroupRunAudit(
            id=r["id"],
            report_no=r["report_no"],
            checklist_id=r["checklist_id"],
            checklist_name=r["checklist_name"],
            status=STATUS_NAMES[r["status"]],
            archived=r["archived"],
            percentage=None if r["percentage"] is None else float(r["percentage"]),
            marks=marks(contents[r["version_id"]], values_of(r["answers"]))
            if r["version_id"] in contents
            else None,
        )
        for r in rows
    ]
    live = [r for r in rows if not r["archived"]]
    return GroupRunOut(
        group_ref=group_ref,
        group_id=rows[0]["group_id"],
        group_name=rows[0]["group_name"],
        location_name=rows[0]["location_name"],
        audit_date=rows[0]["audit_date"],
        audits=audits,
        done=bool(live) and all(r["status"] == SUBMITTED for r in live),
    )
