"""Start, read and answer audits (005 T7; FR-005-01 to 16; BR-005-01 to 06; plan A8, A9, A11,
A12).

Every query runs in the caller's tenant transaction and is limited by the grant: an audit the
caller may not see is a 404, so ids of other people's audits are never confirmed.
"""

from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from getaudits_shared import outbox
from getaudits_shared.activity import write_activity
from getaudits_shared.checklist import Content, walk
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalCallError, InternalRefusal
from getaudits_shared.timeutil import validate_timezone
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from getaudits_audits import governance
from getaudits_audits.access import CREATE, EDIT, VIEW, AuditsContext, Context, path_id
from getaudits_audits.answers import apply_changes, rating, result
from getaudits_audits.schemas import (
    AnswersIn,
    AttachmentOut,
    AuditOut,
    Location,
    PictureLinkOut,
    ScoreOut,
    StartableChecklist,
    StartIn,
)

router = APIRouter(tags=["audits"])

IN_PROGRESS, SUBMITTED = 1, 2
STATUS_NAMES = {IN_PROGRESS: "in_progress", SUBMITTED: "submitted"}
PRODUCER = "audits"

AUDIT_COLUMNS = (
    "a.id, a.report_no, a.status, a.archived, a.archive_reason, a.company_id, a.company_name,"
    " a.location_id, a.location_code, a.location_name, a.time_zone, a.checklist_id,"
    " a.checklist_name, a.department_ids, a.tag_ids, a.version_id, a.version_number,"
    " a.occurrence_id, a.auditor_id, a.auditor_name, a.audit_date, a.revision, a.score,"
    " a.max_score, a.percentage, a.failed_count, a.setup, a.answers, a.started_at,"
    " a.submitted_at, a.submitted_by_name, a.reopened_count, a.updated_at, a.approval_status,"
    " a.start_position, a.submit_position, a.person_seen_id, a.person_seen_name, a.group_id,"
    " a.group_ref, a.group_name"
)


async def log(
    ctx: AuditsContext,
    action: str,
    audit_id: str,
    after: dict[str, Any] | None,
    before: dict[str, Any] | None = None,
) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type="audit",
        entity_id=audit_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="audits",
        user_name=ctx.user_name,
    )


async def event(
    ctx: AuditsContext, kind: str, row: dict[str, Any], extra: dict[str, Any] | None = None
) -> None:
    """`audit.started`, `audit.submitted`, `audit.reopened` or `audit.archived`.

    Every event carries the audit, its occurrence and who acted (what schedules reads);
    `extra` adds a kind's own fields (006 FR-006-41: the submitted result, the archive flag).
    """
    await outbox.enqueue(
        ctx.cur,
        "audits",
        kind,
        {
            "audit_id": row["id"],
            "occurrence_id": row["occurrence_id"],
            "user_id": ctx.user_id,
            "user_name": ctx.user_name,
            **(extra or {}),
        },
        producer=PRODUCER,
    )


async def load(ctx: AuditsContext, audit_id: str, action: str, *, lock: bool = False) -> dict:
    """The audit if the caller may act on it with the action, with its version content."""
    query = sql.SQL(
        "SELECT {columns}, v.content FROM audits.audits a"
        " JOIN audits.checklist_versions v"
        " ON v.tenant_id = a.tenant_id AND v.version_id = a.version_id"
        " WHERE a.id = %s AND {visible}{lock}"
    ).format(
        columns=sql.SQL(AUDIT_COLUMNS),
        visible=ctx.visible_sql(action, "a"),
        lock=sql.SQL(" FOR UPDATE OF a" if lock else ""),
    )
    await ctx.cur.execute(query, (path_id(audit_id),))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Audit not found")
    return row


async def contents_of(ctx: AuditsContext, version_ids: set[str]) -> dict[str, Content]:
    """Each checklist version once, for the rows' marks; one that does not read is left out."""
    await ctx.cur.execute(
        "SELECT version_id, content FROM audits.checklist_versions WHERE version_id = ANY(%s)",
        (list(version_ids),),
    )
    out: dict[str, Content] = {}
    for r in await ctx.cur.fetchall():
        try:
            out[r["version_id"]] = Content.model_validate(r["content"])
        except ValidationError:
            continue
    return out


def to_out(row: dict[str, Any], attachments: list[AttachmentOut] | None = None) -> AuditOut:
    return AuditOut(
        id=row["id"],
        report_no=row["report_no"],
        status=STATUS_NAMES[row["status"]],
        archived=row["archived"],
        archive_reason=row["archive_reason"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        location=Location(
            id=row["location_id"],
            code=row["location_code"],
            name=row["location_name"],
            time_zone=row["time_zone"],
        ),
        checklist_id=row["checklist_id"],
        checklist_name=row["checklist_name"],
        department_ids=list(row["department_ids"]),
        version_id=row["version_id"],
        version_number=row["version_number"],
        occurrence_id=row["occurrence_id"],
        auditor_id=row["auditor_id"],
        auditor_name=row["auditor_name"],
        audit_date=row["audit_date"],
        revision=row["revision"],
        score=float(row["score"]),
        max_score=float(row["max_score"]),
        percentage=None if row["percentage"] is None else float(row["percentage"]),
        rating=rating(None if row["percentage"] is None else float(row["percentage"])),
        failed_count=row["failed_count"],
        setup=row["setup"],
        answers=row["answers"],
        started_at=row["started_at"],
        submitted_at=row["submitted_at"],
        submitted_by_name=row["submitted_by_name"],
        reopened_count=row["reopened_count"],
        updated_at=row["updated_at"],
        approval_status=row["approval_status"],
        start_position=row.get("start_position"),
        submit_position=row.get("submit_position"),
        person_seen_id=row.get("person_seen_id"),
        person_seen_name=row.get("person_seen_name"),
        group_id=row.get("group_id"),
        group_ref=row.get("group_ref"),
        group_name=row.get("group_name"),
        content=row["content"],
        attachments=attachments or [],
    )


_ATTACHMENT_FIELDS = ("id", "question_id", "kind", "file_name", "content_type", "size", "state")
ATTACHMENT_COLUMNS = (
    ", ".join(_ATTACHMENT_FIELDS) + ", added_at, (original_key IS NOT NULL) AS has_original"
)


def attachment_out(row: dict[str, Any]) -> AttachmentOut:
    return AttachmentOut(**{k: row[k] for k in (*_ATTACHMENT_FIELDS, "added_at", "has_original")})


async def full(ctx: AuditsContext, audit_id: str) -> AuditOut:
    """The audit as the caller may view it, with its attachments that are not removed."""
    row = await load(ctx, audit_id, VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {columns} FROM audits.attachments"
            " WHERE audit_id = %s AND state <> 'removed' ORDER BY added_at, id"
        ).format(columns=sql.SQL(ATTACHMENT_COLUMNS)),
        (row["id"],),
    )
    return to_out(row, [attachment_out(r) for r in await ctx.cur.fetchall()])


@router.get(
    "/checklists/startable",
    response_model=list[StartableChecklist],
    response_model_by_alias=True,
    summary="Published checklists the caller may start an audit on (FR-005-02)",
)
async def startable(ctx: Context) -> list[StartableChecklist]:
    ctx.require(CREATE)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT c.id, c.name, c.department_ids, c.tag_ids, c.version_id, v.number,"
            " coalesce(v.content->>'personSeen', 'off') AS person_seen"
            " FROM audits.checklists c JOIN audits.checklist_versions v"
            " ON v.tenant_id = c.tenant_id AND v.version_id = c.version_id"
            " WHERE c.status = 'active' AND c.in_use AND {} ORDER BY lower(c.name), c.id"
        ).format(ctx.checklists_sql(CREATE, "c"))
    )
    return [
        StartableChecklist(
            id=r["id"],
            name=r["name"],
            department_ids=list(r["department_ids"]),
            tag_ids=list(r["tag_ids"]),
            version_id=r["version_id"],
            version_number=r["number"],
            person_seen=person_seen_setting(r["person_seen"]),
        )
        for r in await ctx.cur.fetchall()
    ]


def person_seen_setting(value: Any) -> str:
    """The checklist's person seen setting; anything else reads as off (FR-009-26)."""
    return value if value in ("optional", "required") else "off"


async def startable_checklist(ctx: AuditsContext, checklist_id: str) -> dict[str, Any]:
    """The checklist's current published version, or 422 when audits cannot use it."""
    await ctx.cur.execute(
        "SELECT c.id, c.name, c.department_ids, c.tag_ids, c.version_id, v.number, v.content"
        " FROM audits.checklists c JOIN audits.checklist_versions v"
        " ON v.tenant_id = c.tenant_id AND v.version_id = c.version_id"
        " WHERE c.id = %s AND c.status = 'active' AND c.in_use",
        (checklist_id,),
    )
    checklist = await ctx.cur.fetchone()
    if checklist is None:
        raise ApiError(
            422,
            "checklist_not_available",
            "This checklist is not published or not available for audits",
            {"field": "checklistId", "checklistId": checklist_id},
        )
    return checklist


async def person_seen(
    ctx: AuditsContext, person_id: str | None, location_id: str, setting: str
) -> tuple[str | None, str | None]:
    """The person seen to record (id, name), checked against the checklist's setting and the
    location (FR-009-26): an active person listed for every location or for this one."""
    if setting == "off" or not person_id:
        if setting == "required":
            raise ApiError(
                422, "person_seen_required", "Choose the person seen", {"field": "personSeenId"}
            )
        return None, None
    await ctx.cur.execute(
        "SELECT id, name FROM audits.people_seen WHERE id = %s AND status = 1"
        " AND (cardinality(location_ids) = 0 OR %s = ANY(location_ids))",
        (person_id, location_id),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(
            422,
            "person_seen_not_available",
            "This person is archived or not listed for this location",
            {"field": "personSeenId"},
        )
    return row["id"], row["name"]


async def begin(
    ctx: AuditsContext,
    *,
    body: StartIn,
    time_zone: str,
    checklist: dict[str, Any],
    auditor_id: str,
    auditor_name: str,
    audit_date: Any,
    position: dict[str, Any] | None,
    person: tuple[str | None, str | None],
    group: tuple[str, str, str] | None = None,
) -> str:
    """Inserts one audit with its log row and `audit.started` event; returns its id.

    `group` is (group id, group name, group reference) when a group audit started it.
    """
    content = Content.model_validate(checklist["content"])
    score = result(content, {})
    audit_id = new_id()
    row = {
        "id": audit_id,
        "report_no": await next_report_no(ctx),
        "occurrence_id": body.occurrence_id,
    }
    group_id, group_name, group_ref = group or (None, None, None)
    await ctx.cur.execute(
        "INSERT INTO audits.audits (id, tenant_id, report_no, company_id, company_name,"
        " location_id, location_code, location_name, time_zone, checklist_id, checklist_name,"
        " department_ids, tag_ids, version_id, version_number, occurrence_id, auditor_id,"
        " auditor_name, audit_date, setup, score, max_score, percentage, failed_count,"
        " started_at, started_by, created_at, updated_at, start_position, person_seen_id,"
        " person_seen_name, group_id, group_name, group_ref) VALUES (%s, %s, %s, %s, %s, %s,"
        " %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
        " %s, %s, %s, %s, %s, %s, %s)",
        (
            audit_id,
            ctx.tenant_id,
            row["report_no"],
            body.company_id,
            body.company_name,
            body.location.id,
            body.location.code,
            body.location.name,
            time_zone,
            checklist["id"],
            checklist["name"],
            list(checklist["department_ids"]),
            list(checklist["tag_ids"]),
            checklist["version_id"],
            checklist["number"],
            body.occurrence_id,
            auditor_id,
            auditor_name,
            audit_date,
            Jsonb([s.model_dump(by_alias=True) for s in body.setup]),
            score["score"],
            score["max_score"],
            score["percentage"],
            score["failed_count"],
            ctx.now,
            ctx.user_id,
            ctx.now,
            ctx.now,
            Jsonb(position) if position else None,
            person[0],
            person[1],
            group_id,
            group_name,
            group_ref,
        ),
    )
    await log(
        ctx,
        "start",
        audit_id,
        {
            "reportNo": row["report_no"],
            "checklistId": checklist["id"],
            "versionNumber": checklist["number"],
            "locationId": body.location.id,
            "auditorId": auditor_id,
            "occurrenceId": body.occurrence_id,
            "positionCaptured": position is not None,
            "personSeenId": person[0],
            "groupId": group_id,
            "groupRef": group_ref,
        },
    )
    # 007 plan A19: analytics keeps an in progress row, so the event says what the audit is.
    started = {
        "report_no": row["report_no"],
        "checklist_id": checklist["id"],
        "checklist_name": checklist["name"],
        "version_id": checklist["version_id"],
        "version_number": checklist["number"],
        "department_ids": list(checklist["department_ids"]),
        "tag_ids": list(checklist["tag_ids"]),
        "company_id": body.company_id,
        "company_name": body.company_name,
        "location_id": body.location.id,
        "location_name": body.location.name,
        "time_zone": time_zone,
        "audit_date": audit_date.isoformat(),
        "auditor_id": auditor_id,
        "auditor_name": auditor_name,
        "started_at": ctx.now.isoformat(),
        # 009 T21 (FR-009-26, 28): the person seen is an analytics filter.
        "person_seen_id": person[0],
        "person_seen_name": person[1],
        "group_ref": group_ref,
        "group_name": group_name,
    }
    await event(ctx, "audit.started", row, started)
    return audit_id


async def next_report_no(ctx: AuditsContext) -> str:
    """AUD- and at least six digits, one sequence per tenant (plan A11)."""
    await ctx.cur.execute(
        "INSERT INTO audits.report_counters (tenant_id, next) VALUES (%s, 2)"
        " ON CONFLICT (tenant_id) DO UPDATE SET next = audits.report_counters.next + 1"
        " RETURNING next - 1 AS number",
        (ctx.tenant_id,),
    )
    return f"AUD-{(await ctx.cur.fetchone())['number']:06d}"


@router.post(
    "/audits",
    status_code=201,
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="Start an audit from a checklist's current published version (FR-005-05)",
)
async def start_audit(body: StartIn, ctx: Context, request: Request) -> AuditOut:
    ctx.require(CREATE)
    try:
        time_zone = validate_timezone(body.location.time_zone)
    except ValueError as exc:
        raise ApiError(
            422, "invalid_time_zone", "Unknown time zone", {"field": "location.timeZone"}
        ) from exc
    checklist = await startable_checklist(ctx, body.checklist_id)
    ctx.require_covered(
        CREATE,
        body.company_id,
        body.location.id,
        body.checklist_id,
        checklist["department_ids"],
        checklist["tag_ids"],
    )
    auditor_id = body.auditor_id or ctx.user_id
    ctx.require_auditor(auditor_id)
    auditor_name = ctx.user_name if auditor_id == ctx.user_id else (body.auditor_name or "").strip()
    if not auditor_name:
        raise ApiError(422, "auditor_name_required", "Name the auditor", {"field": "auditorName"})
    audit_date = body.audit_date or ctx.now.astimezone(ZoneInfo(time_zone)).date()
    # 009 T15 (FR-009-19, AC-009-06): governance may require a position within its accuracy.
    position = governance.checked(
        await governance.rules(request, ctx.tenant_id), "start", body.position
    )
    # 009 T21 (FR-009-26): the person seen, as the checklist asks.
    setting = person_seen_setting((checklist["content"] or {}).get("personSeen"))
    person = await person_seen(ctx, body.person_seen_id, body.location.id, setting)
    audit_id = await begin(
        ctx,
        body=body,
        time_zone=time_zone,
        checklist=checklist,
        auditor_id=auditor_id,
        auditor_name=auditor_name,
        audit_date=audit_date,
        position=position,
        person=person,
    )
    return await full(ctx, audit_id)


@router.get(
    "/audits/{audit_id}",
    response_model=AuditOut,
    response_model_by_alias=True,
    summary="One audit with its checklist version's content (FR-005-08)",
)
async def get_audit(audit_id: str, ctx: Context) -> AuditOut:
    ctx.require(VIEW)
    return await full(ctx, audit_id)


@router.get(
    "/audits/{audit_id}/questions/{question_id}/picture",
    response_model=PictureLinkOut,
    response_model_by_alias=True,
    summary="A short-lived link to the question's reference picture (019 FR-019-04)",
)
async def question_picture(
    audit_id: str, question_id: str, ctx: Context, request: Request
) -> PictureLinkOut:
    ctx.require(VIEW)
    row = await load(ctx, audit_id, VIEW)
    content = Content.model_validate(row["content"])
    question = next((p.question for p in walk(content) if p.question.id == question_id), None)
    if question is None or question.picture is None:
        raise ApiError(404, "not_found", "This question has no picture")
    forms: governance.Transport | None = getattr(request.app.state, "forms", None)
    if forms is None:
        raise ApiError(503, "pictures_unavailable", "Pictures cannot be shown right now")
    try:
        found = await forms.call("picture_link", ctx.tenant_id, key=question.picture.key)
    except InternalRefusal as exc:
        if exc.code == "not_found":
            raise ApiError(404, "not_found", "The picture is no longer there") from exc
        raise ApiError(503, "pictures_unavailable", "Pictures cannot be shown right now") from exc
    except InternalCallError as exc:
        raise ApiError(503, "pictures_unavailable", "Pictures cannot be shown right now") from exc
    return PictureLinkOut(url=found["url"])


@router.put(
    "/audits/{audit_id}/answers",
    response_model=ScoreOut,
    response_model_by_alias=True,
    summary="Save answer changes on the current revision (FR-005-13, 15; plan A9)",
)
async def save_answers(audit_id: str, body: AnswersIn, ctx: Context) -> ScoreOut:
    ctx.require(EDIT)
    row = await load(ctx, audit_id, EDIT, lock=True)
    if row["status"] != IN_PROGRESS or row["archived"]:
        raise ApiError(409, "not_in_progress", "Only an audit in progress takes answers")
    if body.base_revision != row["revision"]:
        raise ApiError(
            409,
            "stale_revision",
            "The audit changed since this copy was loaded",
            {"revision": row["revision"]},
        )
    content = Content.model_validate(row["content"])
    answers = apply_changes(content, row["answers"], body.changes, user_id=ctx.user_id, at=ctx.now)
    score = result(content, answers)
    revision = row["revision"] + 1
    await ctx.cur.execute(
        "UPDATE audits.audits SET answers = %s, revision = %s, score = %s, max_score = %s,"
        " percentage = %s, failed_count = %s, updated_at = %s WHERE id = %s",
        (
            Jsonb(answers),
            revision,
            score["score"],
            score["max_score"],
            score["percentage"],
            score["failed_count"],
            ctx.now,
            row["id"],
        ),
    )
    question_ids = list(dict.fromkeys(c.question_id for c in body.changes))
    await log(ctx, "answer", row["id"], {"questionIds": question_ids, "revision": revision})
    return ScoreOut(revision=revision, **score)
