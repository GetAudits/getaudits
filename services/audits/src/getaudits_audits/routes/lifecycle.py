"""The audits list, submit, reopen, archive, restore, cancel and activity (005 T8; FR-005-17 to
27; BR-005-02, 04; AC-005-01, 03, 08, 09)."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from getaudits_shared.checklist import Content
from getaudits_shared.errors import ApiError
from psycopg import sql

from getaudits_audits.access import ARCHIVE, EDIT, REOPEN, VIEW, AuditsContext, Context
from getaudits_audits.answers import rating, result
from getaudits_audits.routes.audits import (
    IN_PROGRESS,
    STATUS_NAMES,
    SUBMITTED,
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


@router.get(
    "/audits",
    response_model=AuditPage,
    response_model_by_alias=True,
    summary="Audits the caller may see, filtered, searched, sorted and paged (FR-005-22, 23)",
)
async def list_audits(
    ctx: Context,
    page: Annotated[int, Query(ge=1)] = 1,
    size: int = 25,
    sort: Annotated[Literal[tuple(SORTS)], Query()] = "updatedAt",  # type: ignore[valid-type]
    direction: Annotated[Literal["asc", "desc"], Query()] = "desc",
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
) -> AuditPage:
    ctx.require(VIEW)
    _size(size)
    if date_from and date_to and date_to < date_from:
        raise ApiError(422, "invalid_range", "The end date is before the start date")
    where: list[sql.Composable] = [ctx.visible_sql(VIEW, "a"), sql.SQL("a.archived = %s")]
    params: list[Any] = [archived]

    def add(clause: str, value: Any) -> None:
        where.append(sql.SQL(clause))
        params.append(value)

    if date_from:
        add("a.audit_date >= %s", date_from)
    if date_to:
        add("a.audit_date <= %s", date_to)
    if updated_from:
        add("a.updated_at >= %s", updated_from)
    if updated_to:
        add("a.updated_at <= %s", updated_to)
    for column, values in (
        ("company_id", company_id),
        ("checklist_id", checklist_id),
        ("location_id", location_id),
        ("auditor_id", auditor_id),
    ):
        if values:
            add(f"a.{column}::text = ANY(%s::text[])", values)
    if department_id:
        add("a.department_ids && %s::text[]", department_id)
    if version_number is not None:
        add("a.version_number = %s", version_number)
    if status:
        add("a.status = %s", IN_PROGRESS if status == "in_progress" else SUBMITTED)
    if score_min is not None:
        add("a.percentage >= %s", score_min)
    if score_max is not None:
        add("a.percentage <= %s", score_max)
    if search and search.strip():
        pattern = _like(search.strip())
        where.append(
            sql.SQL(
                "(a.report_no ILIKE %s OR a.company_name ILIKE %s OR a.checklist_name ILIKE %s"
                " OR a.location_name ILIKE %s OR a.auditor_name ILIKE %s)"
            )
        )
        params.extend([pattern] * 5)
    condition = sql.SQL(" AND ").join(where)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM audits.audits a WHERE {}").format(condition), params
    )
    total = (await ctx.cur.fetchone())["n"]
    order = sql.SQL("{} {} NULLS LAST, a.id {}").format(
        sql.SQL(SORTS[sort]), sql.SQL(direction.upper()), sql.SQL(direction.upper())
    )
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.id, a.report_no, a.company_id, a.company_name, a.checklist_id,"
            " a.checklist_name, a.version_number, a.department_ids, a.location_id,"
            " a.location_name, a.time_zone, a.audit_date, a.updated_at, a.auditor_id,"
            " a.auditor_name, a.status, a.archived, a.score, a.max_score, a.percentage,"
            " a.failed_count FROM audits.audits a WHERE {} ORDER BY {} LIMIT %s OFFSET %s"
        ).format(condition, order),
        [*params, size, (page - 1) * size],
    )
    items = []
    for r in await ctx.cur.fetchall():
        pct = None if r["percentage"] is None else float(r["percentage"])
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
async def submit(audit_id: str, ctx: Context) -> AuditOut:
    ctx.require(EDIT)
    row = await load(ctx, audit_id, EDIT, lock=True)
    if row["status"] != IN_PROGRESS or row["archived"]:
        raise ApiError(409, "not_in_progress", "Only an audit in progress can be submitted")
    content = Content.model_validate(row["content"])
    photos, pending = await _attachment_counts(ctx, row["id"])
    found = problems(content, row["answers"], photos, pending)
    if found:
        raise ApiError(422, "incomplete", "The audit is not complete", {"problems": found})
    score = result(content, row["answers"])
    await ctx.cur.execute(
        "UPDATE audits.audits SET status = %s, score = %s, max_score = %s, percentage = %s,"
        " failed_count = %s, submitted_at = %s, submitted_by = %s, submitted_by_name = %s,"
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
        },
    )
    await event(ctx, "audit.submitted", row)
    return await _reload(ctx, row["id"])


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
