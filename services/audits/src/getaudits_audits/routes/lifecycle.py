"""The audits list, submit, reopen, archive, restore, cancel and activity (005 T8; FR-005-17 to
27; BR-005-02, 04; AC-005-01, 03, 08, 09)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from getaudits_shared.checklist import Content, failed_questions, marks, walk
from getaudits_shared.csvexport import MAX_ROWS, csv_text
from getaudits_shared.errors import ApiError
from psycopg import sql
from psycopg.types.json import Jsonb

from getaudits_audits import governance, media
from getaudits_audits.access import ARCHIVE, EDIT, REOPEN, VIEW, AuditsContext, Context
from getaudits_audits.answers import rating, result, values_of
from getaudits_audits.routes.audits import (
    IN_PROGRESS,
    STATUS_NAMES,
    SUBMITTED,
    contents_of,
    event,
    full,
    load,
    log,
)
from getaudits_audits.schemas import (
    ActivityOut,
    ActivityPage,
    ArchiveIn,
    AuditOut,
    AuditPage,
    AuditRow,
    FilterOptionsOut,
    ReasonIn,
    SubmitIn,
)
from getaudits_audits.submit import problems

router = APIRouter(tags=["audits"])

SIZES = (10, 15, 25, 50, 100)
SORTS = {
    "reportNo": "a.report_no",
    "companyName": "lower(a.company_name)",
    "checklistName": "lower(a.checklist_name)",
    "versionNumber": "a.version_number",
    "locationName": "lower(a.location_name)",
    "auditDate": "a.audit_date",
    "updatedAt": "a.updated_at",
    "auditorName": "lower(a.auditor_name)",
    "status": "a.status",
    "score": "a.percentage",
}
HexIds = Annotated[list[str] | None, Query()]


def _size(size: int) -> None:
    if size not in SIZES:
        raise ApiError(
            422, "invalid_size", f"Page size must be one of {', '.join(map(str, SIZES))}"
        )


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get(
    "/audits/filters",
    response_model=FilterOptionsOut,
    response_model_by_alias=True,
    summary="Names for the list filters, from the audits the caller can see (FR-005-23)",
)
async def filter_options(ctx: Context) -> FilterOptionsOut:
    ctx.require(VIEW)
    visible = ctx.visible_sql(VIEW, "a")

    async def pairs(id_col: str, name_col: str) -> list[dict[str, Any]]:
        # The latest name wins when a copy was renamed; names sort for the dropdowns.
        await ctx.cur.execute(
            sql.SQL(
                "SELECT DISTINCT ON (a.{id}) a.{id} AS id, a.{name} AS name"
                " FROM audits.audits a WHERE {visible} ORDER BY a.{id}, a.updated_at DESC"
            ).format(id=sql.Identifier(id_col), name=sql.Identifier(name_col), visible=visible)
        )
        return sorted(await ctx.cur.fetchall(), key=lambda r: (r["name"].lower(), r["id"]))

    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.checklist_id AS id,"
            " (array_agg(a.checklist_name ORDER BY a.updated_at DESC))[1] AS name,"
            " array_agg(DISTINCT a.version_number ORDER BY a.version_number) AS versions"
            " FROM audits.audits a WHERE {visible} GROUP BY a.checklist_id"
        ).format(visible=visible)
    )
    checklists = sorted(await ctx.cur.fetchall(), key=lambda r: (r["name"].lower(), r["id"]))
    await ctx.cur.execute(
        sql.SQL(
            "SELECT DISTINCT unnest(a.department_ids)::text AS id FROM audits.audits a"
            " WHERE {visible} ORDER BY 1"
        ).format(visible=visible)
    )
    departments = [r["id"].strip() for r in await ctx.cur.fetchall()]
    return FilterOptionsOut(
        companies=await pairs("company_id", "company_name"),
        checklists=checklists,
        locations=await pairs("location_id", "location_name"),
        auditors=await pairs("auditor_id", "auditor_name"),
        department_ids=departments,
    )


@dataclass(frozen=True)
class AuditFilters:
    """The list's filters (FR-005-22, 23), shared by the list and its export (FR-006-29)."""

    search: str | None
    archived: bool
    date_from: date | None
    date_to: date | None
    updated_from: datetime | None
    updated_to: datetime | None
    company_id: list[str] | None
    checklist_id: list[str] | None
    version_number: int | None
    department_id: list[str] | None
    location_id: list[str] | None
    auditor_id: list[str] | None
    status: str | None
    score_min: float | None
    score_max: float | None
    # 009 T21 (FR-009-26, 28): the audits of one group start, and the person seen.
    group_ref: str | None = None
    person_seen_id: list[str] | None = None


def audit_filters(
    search: Annotated[str | None, Query(max_length=200)] = None,
    archived: bool = False,
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    updated_from: Annotated[datetime | None, Query(alias="updatedFrom")] = None,
    updated_to: Annotated[datetime | None, Query(alias="updatedTo")] = None,
    company_id: Annotated[list[str] | None, Query(alias="companyId")] = None,
    checklist_id: Annotated[list[str] | None, Query(alias="checklistId")] = None,
    version_number: Annotated[int | None, Query(alias="versionNumber", ge=1)] = None,
    department_id: Annotated[list[str] | None, Query(alias="departmentId")] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId")] = None,
    auditor_id: Annotated[list[str] | None, Query(alias="auditorId")] = None,
    status: Annotated[Literal["in_progress", "submitted"] | None, Query()] = None,
    score_min: Annotated[float | None, Query(alias="scoreMin", ge=0, le=100)] = None,
    score_max: Annotated[float | None, Query(alias="scoreMax", ge=0, le=100)] = None,
    group_ref: Annotated[str | None, Query(alias="groupRef", pattern=r"^[0-9a-f]{32}$")] = None,
    person_seen_id: Annotated[list[str] | None, Query(alias="personSeenId")] = None,
) -> AuditFilters:
    if date_from and date_to and date_to < date_from:
        raise ApiError(422, "invalid_range", "The end date is before the start date")
    return AuditFilters(
        search,
        archived,
        date_from,
        date_to,
        updated_from,
        updated_to,
        company_id,
        checklist_id,
        version_number,
        department_id,
        location_id,
        auditor_id,
        status,
        score_min,
        score_max,
        group_ref,
        person_seen_id,
    )


Filters = Annotated[AuditFilters, Depends(audit_filters)]


def filter_sql(ctx: AuditsContext, f: AuditFilters) -> tuple[sql.Composable, list[Any]]:
    """The WHERE condition and its parameters for the audits the caller may see."""
    where: list[sql.Composable] = [ctx.visible_sql(VIEW, "a"), sql.SQL("a.archived = %s")]
    params: list[Any] = [f.archived]

    def add(clause: str, value: Any) -> None:
        where.append(sql.SQL(clause))
        params.append(value)

    if f.date_from:
        add("a.audit_date >= %s", f.date_from)
    if f.date_to:
        add("a.audit_date <= %s", f.date_to)
    if f.updated_from:
        add("a.updated_at >= %s", f.updated_from)
    if f.updated_to:
        add("a.updated_at <= %s", f.updated_to)
    for column, values in (
        ("company_id", f.company_id),
        ("checklist_id", f.checklist_id),
        ("location_id", f.location_id),
        ("auditor_id", f.auditor_id),
        ("person_seen_id", f.person_seen_id),
    ):
        if values:
            add(f"a.{column}::text = ANY(%s::text[])", values)
    if f.department_id:
        add("a.department_ids && %s::text[]", f.department_id)
    if f.group_ref:
        add("a.group_ref = %s", f.group_ref)
    if f.version_number is not None:
        add("a.version_number = %s", f.version_number)
    if f.status:
        add("a.status = %s", IN_PROGRESS if f.status == "in_progress" else SUBMITTED)
    if f.score_min is not None:
        add("a.percentage >= %s", f.score_min)
    if f.score_max is not None:
        add("a.percentage <= %s", f.score_max)
    if f.search and f.search.strip():
        pattern = _like(f.search.strip())
        where.append(
            sql.SQL(
                "(a.report_no ILIKE %s OR a.company_name ILIKE %s OR a.checklist_name ILIKE %s"
                " OR a.location_name ILIKE %s OR a.auditor_name ILIKE %s)"
            )
        )
        params.extend([pattern] * 5)
    return sql.SQL(" AND ").join(where), params


def _order(sort: str, direction: str) -> sql.Composable:
    return sql.SQL("{} {} NULLS LAST, a.id {}").format(
        sql.SQL(SORTS[sort]), sql.SQL(direction.upper()), sql.SQL(direction.upper())
    )


Sort = Annotated[Literal[tuple(SORTS)], Query()]  # type: ignore[valid-type]
Direction = Annotated[Literal["asc", "desc"], Query()]

# Export columns (FR-006-29): key, header and how a row shows it. Times are local to the site.
EXPORT_LIMIT = MAX_ROWS
EXPORT_COLUMNS: dict[str, tuple[str, Callable[[dict[str, Any]], Any]]] = {
    "reportNo": ("Report number", lambda r: r["report_no"]),
    "companyName": ("Company", lambda r: r["company_name"]),
    "checklistName": ("Checklist", lambda r: r["checklist_name"]),
    "versionNumber": ("Version", lambda r: r["version_number"]),
    "locationName": ("Location", lambda r: r["location_name"]),
    "auditDate": ("Audit date", lambda r: r["audit_date"].isoformat()),
    "auditorName": ("Auditor", lambda r: r["auditor_name"]),
    "status": ("Status", lambda r: "Submitted" if r["status"] == SUBMITTED else "In progress"),
    "score": ("Score", lambda r: float(r["score"])),
    "maxScore": ("Maximum", lambda r: float(r["max_score"])),
    "percentage": (
        "Percentage",
        lambda r: None if r["percentage"] is None else float(r["percentage"]),
    ),
    "rating": ("Rating", lambda r: RATING_LABELS[_rating(r)]),
    "failedCount": ("Failed answers", lambda r: r["failed_count"]),
    "submittedAt": ("Submitted", lambda r: local_time(r["submitted_at"], r["time_zone"])),
    "updatedAt": ("Updated", lambda r: local_time(r["updated_at"], r["time_zone"])),
}
RATING_LABELS = {
    "good": "Good",
    "needs_improvement": "Needs improvement",
    "poor": "Poor",
    "not_scored": "Not scored",
}


def _rating(row: dict[str, Any]) -> str:
    return rating(None if row["percentage"] is None else float(row["percentage"]))


def local_time(value: datetime | None, zone: str) -> str | None:
    """ISO local time with the zone named, for example 2027-01-06T17:30:00+05:30 (Asia/Kolkata)."""
    if value is None:
        return None
    return f"{value.astimezone(ZoneInfo(zone)).isoformat(timespec='seconds')} ({zone})"


@router.get(
    "/audits/export",
    response_class=Response,
    summary="CSV of the filtered audits with the chosen columns (FR-006-29)",
    responses={200: {"content": {"text/csv": {}}}},
)
async def export_audits(
    ctx: Context,
    filters: Filters,
    columns: Annotated[str, Query(min_length=1, max_length=500)],
    sort: Sort = "updatedAt",
    direction: Direction = "desc",
) -> Response:
    ctx.require(VIEW)
    keys = [k.strip() for k in columns.split(",") if k.strip()]
    unknown = [k for k in keys if k not in EXPORT_COLUMNS]
    if not keys or unknown:
        raise ApiError(422, "unknown_columns", "Choose columns the list has", {"unknown": unknown})
    condition, params = filter_sql(ctx, filters)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.report_no, a.company_name, a.checklist_name, a.version_number,"
            " a.location_name, a.time_zone, a.audit_date, a.auditor_name, a.status, a.score,"
            " a.max_score, a.percentage, a.failed_count, a.submitted_at, a.updated_at"
            " FROM audits.audits a WHERE {} ORDER BY {} LIMIT %s"
        ).format(condition, _order(sort, direction)),
        [*params, EXPORT_LIMIT + 1],
    )
    rows = await ctx.cur.fetchall()
    if len(rows) > EXPORT_LIMIT:
        raise ApiError(
            422,
            "too_many_rows",
            f"An export holds at most {EXPORT_LIMIT} rows. Narrow the filters.",
        )
    chosen = [(k, EXPORT_COLUMNS[k][0]) for k in keys]
    shown = ({k: EXPORT_COLUMNS[k][1](r) for k in keys} for r in rows)
    text = "".join(csv_text(chosen, shown, limit=EXPORT_LIMIT))
    name = f"audits-{ctx.now:%Y%m%d}.csv"
    return Response(
        content=text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/audits",
    response_model=AuditPage,
    response_model_by_alias=True,
    summary="Audits the caller may see, filtered, searched, sorted and paged (FR-005-22, 23)",
)
async def list_audits(
    ctx: Context,
    filters: Filters,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    sort: Sort = "updatedAt",
    direction: Direction = "desc",
) -> AuditPage:
    ctx.require(VIEW)
    _size(size)
    condition, params = filter_sql(ctx, filters)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM audits.audits a WHERE {}").format(condition), params
    )
    total = (await ctx.cur.fetchone())["n"]
    order = _order(sort, direction)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.id, a.report_no, a.company_id, a.company_name, a.checklist_id,"
            " a.checklist_name, a.version_number, a.department_ids, a.location_id,"
            " a.location_name, a.time_zone, a.audit_date, a.updated_at, a.auditor_id,"
            " a.auditor_name, a.status, a.archived, a.score, a.max_score, a.percentage,"
            " a.failed_count, a.approval_status, a.person_seen_id, a.person_seen_name,"
            " a.group_ref, a.group_name, a.version_id, a.answers"
            " FROM audits.audits a WHERE {} ORDER BY {}"
            " LIMIT %s OFFSET %s"
        ).format(condition, order),
        [*params, size, (page - 1) * size],
    )
    rows = await ctx.cur.fetchall()
    contents = await contents_of(ctx, {r["version_id"] for r in rows})
    items = []
    for r in rows:
        pct = None if r["percentage"] is None else float(r["percentage"])
        content = contents.get(r["version_id"])
        items.append(
            AuditRow(
                id=r["id"],
                report_no=r["report_no"],
                company_id=r["company_id"],
                company_name=r["company_name"],
                checklist_id=r["checklist_id"],
                checklist_name=r["checklist_name"],
                version_number=r["version_number"],
                department_ids=list(r["department_ids"]),
                location_id=r["location_id"],
                location_name=r["location_name"],
                time_zone=r["time_zone"],
                audit_date=r["audit_date"],
                updated_at=r["updated_at"],
                auditor_id=r["auditor_id"],
                auditor_name=r["auditor_name"],
                status=STATUS_NAMES[r["status"]],
                archived=r["archived"],
                score=float(r["score"]),
                max_score=float(r["max_score"]),
                percentage=pct,
                rating=rating(pct),
                failed_count=r["failed_count"],
                marks=None if content is None else marks(content, values_of(r["answers"])),
                approval_status=r["approval_status"],
                person_seen_id=r["person_seen_id"],
                person_seen_name=r["person_seen_name"],
                group_ref=r["group_ref"],
                group_name=r["group_name"],
            )
        )
    return AuditPage(items=items, total=total, page=page, size=size)


async def _attachment_counts(ctx: AuditsContext, audit_id: str) -> tuple[dict, dict]:
    await ctx.cur.execute(
        "SELECT question_id, count(*) FILTER (WHERE state = 'stored' AND kind = 'photo') AS photos,"
        " count(*) FILTER (WHERE state = 'pending') AS pending FROM audits.attachments"
        " WHERE audit_id = %s GROUP BY question_id",
        (audit_id,),
    )
    rows = await ctx.cur.fetchall()
    return (
        {r["question_id"]: r["photos"] for r in rows},
        {r["question_id"]: r["pending"] for r in rows},
    )


async def _reload(ctx: AuditsContext, audit_id: str) -> AuditOut:
    return await full(ctx, audit_id)


@router.post(
    "/audits/{audit_id}/submit",
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="Submit: check, score of record, read only (FR-005-17, 18)",
)
async def submit(
    audit_id: str, ctx: Context, request: Request, body: SubmitIn | None = None
) -> AuditOut:
    ctx.require(EDIT)
    row = await load(ctx, audit_id, EDIT, lock=True)
    if row["status"] != IN_PROGRESS or row["archived"]:
        raise ApiError(409, "not_in_progress", "Only an audit in progress can be submitted")
    content = Content.model_validate(row["content"])
    photos, pending = await _attachment_counts(ctx, row["id"])
    found = problems(content, row["answers"], photos, pending)
    if found:
        raise ApiError(422, "incomplete", "The audit is not complete", {"problems": found})
    # 009 T15 (FR-009-19): governance may require a position within its accuracy at submit.
    position = governance.checked(
        await governance.rules(request, ctx.tenant_id),
        "completion",
        body.position if body else None,
    )
    score = result(content, row["answers"])
    await ctx.cur.execute(
        "UPDATE audits.audits SET status = %s, score = %s, max_score = %s, percentage = %s,"
        " failed_count = %s, submitted_at = %s, submitted_by = %s, submitted_by_name = %s,"
        # 009 T4: a new submission starts with no approval; workflows may hold it again.
        " approval_status = 'none', approval_id = NULL, submit_position = %s,"
        " revision = revision + 1, updated_at = %s WHERE id = %s",
        (
            SUBMITTED,
            score["score"],
            score["max_score"],
            score["percentage"],
            score["failed_count"],
            ctx.now,
            ctx.user_id,
            ctx.user_name,
            Jsonb(position) if position else None,
            ctx.now,
            row["id"],
        ),
    )
    await log(
        ctx,
        "submit",
        row["id"],
        {
            "score": score["score"],
            "maxScore": score["max_score"],
            "percentage": score["percentage"],
            "failedCount": score["failed_count"],
            "positionCaptured": position is not None,
        },
    )
    await event(ctx, "audit.submitted", row, submitted_data(row, content, score, ctx.now))
    # 009 T7: its stored files go to the media gallery with the submitted facets.
    await media.send_added(ctx.cur, [row["id"]])
    return await _reload(ctx, row["id"])


def _failed(question: Any, chosen: object) -> dict[str, Any]:
    """One failed question as actions and notifications read it (019 plan A5, A6)."""
    picked = chosen if isinstance(chosen, list) else []
    notify = question.notify_on_fail
    return {
        "id": question.id,
        "text": question.text,
        "answer": ", ".join(o.label for o in question.options if o.id in picked),
        "action_required": question.action_required,
        "notify_user_ids": list(notify.user_ids),
        "notify_role_ids": list(notify.role_ids),
        "tag_ids": list(question.tag_ids),
    }


def submitted_data(
    row: dict[str, Any], content: Content, score: dict[str, Any], at: datetime
) -> dict[str, Any]:
    """FR-006-41: what reports, actions and notifications need from a submitted audit."""
    questions = {placed.question.id: placed.question for placed in walk(content)}
    answers = values_of(row["answers"])
    failed = failed_questions(content, answers)
    pct = score["percentage"]
    return {
        "report_no": row["report_no"],
        "score": score["score"],
        "max_score": score["max_score"],
        "percentage": pct,
        "rating": rating(pct),
        "failed_count": score["failed_count"],
        "failed_questions": [_failed(questions[qid], answers.get(qid)) for qid in failed],
        "checklist_id": row["checklist_id"],
        "checklist_name": row["checklist_name"],
        "version_id": row["version_id"],
        "version_number": row["version_number"],
        "department_ids": list(row["department_ids"]),
        "tag_ids": list(row["tag_ids"]),  # 007 plan A7: analytics scopes by checklist tag
        "company_id": row["company_id"],
        "company_name": row["company_name"],
        "location_id": row["location_id"],
        "location_name": row["location_name"],
        "time_zone": row["time_zone"],
        "audit_date": row["audit_date"].isoformat(),
        "auditor_id": row["auditor_id"],
        "auditor_name": row["auditor_name"],
        "submitted_at": at.isoformat(),
    }


@router.post(
    "/audits/{audit_id}/reopen",
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="Reopen a submitted audit with a reason (FR-005-19)",
)
async def reopen(audit_id: str, body: ReasonIn, ctx: Context) -> AuditOut:
    ctx.require(REOPEN)
    row = await load(ctx, audit_id, REOPEN, lock=True)
    if row["status"] != SUBMITTED or row["archived"]:
        raise ApiError(409, "not_submitted", "Only a submitted audit can be reopened")
    await ctx.cur.execute(
        "UPDATE audits.audits SET status = %s, submitted_at = NULL, submitted_by = NULL,"
        " submitted_by_name = NULL, reopened_count = reopened_count + 1,"
        " revision = revision + 1, updated_at = %s WHERE id = %s",
        (IN_PROGRESS, ctx.now, row["id"]),
    )
    await log(
        ctx,
        "reopen",
        row["id"],
        {"reason": body.reason},
        {"submittedAt": row["submitted_at"].isoformat(), "percentage": _num(row["percentage"])},
    )
    await event(ctx, "audit.reopened", row)
    return await _reload(ctx, row["id"])


def _num(value: Any) -> float | None:
    return None if value is None else float(value)


async def _set_archived(
    ctx: AuditsContext, row: dict, archived: bool, reason: str | None, action: str
) -> AuditOut:
    await ctx.cur.execute(
        "UPDATE audits.audits SET archived = %s, archive_reason = %s, updated_at = %s"
        " WHERE id = %s",
        (archived, reason, ctx.now, row["id"]),
    )
    await log(
        ctx,
        action,
        row["id"],
        {"archived": archived, "reason": reason},
        {"archived": row["archived"], "reason": row["archive_reason"]},
    )
    # 006 plan A2: reports withdraws (or restores) the audit's report; actions follows it.
    await event(ctx, "audit.archived", row, {"archived": archived, "reason": reason})
    # 009 T7 (FR-009-13): archived audits leave the gallery; a restored submitted one returns.
    if archived:
        await media.send_removed(ctx.cur, row["id"])
    else:
        await media.send_added(ctx.cur, [row["id"]])
    return await _reload(ctx, row["id"])


@router.post(
    "/audits/{audit_id}/archive",
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="Archive an audit (FR-005-20)",
)
async def archive(audit_id: str, ctx: Context, body: ArchiveIn | None = None) -> AuditOut:
    ctx.require(ARCHIVE)
    row = await load(ctx, audit_id, ARCHIVE, lock=True)
    if row["archived"]:
        raise ApiError(409, "already_archived", "This audit is already archived")
    return await _set_archived(ctx, row, True, (body.reason if body else None) or None, "archive")


@router.post(
    "/audits/{audit_id}/restore",
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="Restore an archived audit (FR-005-26)",
)
async def restore(audit_id: str, ctx: Context) -> AuditOut:
    ctx.require(ARCHIVE)
    row = await load(ctx, audit_id, ARCHIVE, lock=True)
    if not row["archived"]:
        raise ApiError(409, "not_archived", "This audit is not archived")
    return await _set_archived(ctx, row, False, None, "restore")


@router.post(
    "/audits/{audit_id}/cancel",
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="Cancel an audit in progress: archived with the reason cancelled (FR-005-20)",
)
async def cancel(audit_id: str, ctx: Context) -> AuditOut:
    if ctx.has(ARCHIVE):
        row = await load(ctx, audit_id, ARCHIVE, lock=True)
    else:
        ctx.require(EDIT)
        row = await load(ctx, audit_id, EDIT, lock=True)
        if row["auditor_id"] != ctx.user_id:
            raise ApiError(403, "forbidden", "Only the auditor or archive access can cancel")
    if row["status"] != IN_PROGRESS or row["archived"]:
        raise ApiError(409, "not_in_progress", "Only an audit in progress can be cancelled")
    return await _set_archived(ctx, row, True, "cancelled", "cancel")


@router.get(
    "/audits/{audit_id}/activity",
    response_model=ActivityPage,
    response_model_by_alias=True,
    summary="An audit's activity log, newest first (FR-005-21)",
)
async def activity(
    audit_id: str,
    ctx: Context,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ActivityPage:
    ctx.require(VIEW)
    row = await load(ctx, audit_id, VIEW)
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM audits.activity_log WHERE entity_type = 'audit'"
        " AND entity_id = %s",
        (row["id"],),
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        "SELECT id, at, action, user_id, user_name, before, after FROM audits.activity_log"
        " WHERE entity_type = 'audit' AND entity_id = %s ORDER BY at DESC, id DESC"
        " LIMIT %s OFFSET %s",
        (row["id"], size, (page - 1) * size),
    )
    items = [ActivityOut.model_validate(dict(r)) for r in await ctx.cur.fetchall()]
    return ActivityPage(items=items, total=total, page=page, size=size)
