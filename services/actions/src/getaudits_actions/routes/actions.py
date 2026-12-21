"""Raise and read actions (006 T7; FR-006-01, 02, 05, 07, 17, 19; plan A8).

Raising checks the caller may create actions at the place (and for the checklist, when the
action comes from an audit). Reading shows only actions the caller may see: in scope, and,
without `others`, only those assigned to them or raised by them.
"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError
from psycopg import AsyncCursor, sql

from getaudits_actions import matching
from getaudits_actions.access import CREATE, VIEW, ActionsContext, Context, path_id
from getaudits_actions.platform import Platform
from getaudits_actions.raising import (
    CLOSED,
    STATUS_NAMES,
    SUBMITTED,
    Actor,
    AuditRef,
    Draft,
    Place,
    raise_action,
)
from getaudits_actions.routes.configurations import ensure_default
from getaudits_actions.schemas import ActionOut, Assignee, PriorityOut, RaiseIn

router = APIRouter(tags=["actions"])


def is_overdue(row: dict[str, Any], now: datetime) -> bool:
    """BR-006-02: open, in progress or rejected, and past its due time."""
    return (
        row["due_at"] is not None
        and row["status"] not in (SUBMITTED, CLOSED)
        and not row["archived"]
        and row["due_at"] < now
    )


def action_out(row: dict[str, Any], assignees: list[dict[str, Any]], now: datetime) -> ActionOut:
    priority = (
        PriorityOut(
            id=row["priority_key"], label=row["priority_label"], color=row["priority_colour"]
        )
        if row["priority_key"]
        else None
    )
    return ActionOut(
        id=row["id"],
        number=row["number"],
        title=row["title"],
        description=row["description"],
        source=row["source"],
        status=STATUS_NAMES[row["status"]],
        overdue=is_overdue(row, now),
        archived=row["archived"],
        action_type=row["action_type"],
        configuration_id=row["configuration_id"],
        configuration_version=row["configuration_version"],
        priority=priority,
        due_at=row["due_at"],
        time_zone=row["time_zone"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        location_id=row["location_id"],
        location_name=row["location_name"],
        checklist_id=row["checklist_id"],
        checklist_name=row["checklist_name"],
        version_id=row["version_id"],
        department_ids=list(row["department_ids"]),
        audit_id=row["audit_id"],
        report_no=row["report_no"],
        audit_date=row["audit_date"],
        question_id=row["question_id"],
        question_text=row["question_text"],
        repeat_of=row["repeat_of"],
        duplicate_of=row["duplicate_of"],
        raised_by=row["raised_by"],
        raised_by_name=row["raised_by_name"],
        schedule_id=row.get("schedule_id"),
        scheduled_for=row.get("scheduled_for"),
        raised_at=row["raised_at"],
        assignees=[
            Assignee(user_id=a["user_id"], email=a["email"], name=a["name"]) for a in assignees
        ],
        custom_fields=row["custom_fields"],
        resolution=row["resolution"],
        revision=row["revision"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        started_at=row["started_at"],
        submitted_at=row["submitted_at"],
        submitted_by=row["submitted_by"],
        submitted_by_name=row["submitted_by_name"],
        closed_at=row["closed_at"],
        closed_by=row["closed_by"],
        closed_by_name=row["closed_by_name"],
        rejected_reason=row["rejected_reason"],
        approval_status=row.get("approval_status", "none"),
        reopened_count=row["reopened_count"],
    )


async def assignees_of(cur: AsyncCursor, action_ids: list[str]) -> dict[str, list[dict]]:
    """Current assignees of each action, in the order they were added."""
    out: dict[str, list[dict]] = {a: [] for a in action_ids}
    if not action_ids:
        return out
    await cur.execute(
        "SELECT action_id, user_id, email, name FROM actions.action_assignees"
        " WHERE action_id = ANY(%s) AND removed_at IS NULL ORDER BY added_at, id",
        (action_ids,),
    )
    for r in await cur.fetchall():
        out[r["action_id"]].append(r)
    return out


async def load(ctx: ActionsContext, action_id: str, action: str = VIEW, *, lock: bool = False):
    """The action if the caller may act on it with the verb; otherwise 404."""
    query = sql.SQL("SELECT x.* FROM actions.actions x WHERE x.id = %s AND {visible}{lock}").format(
        visible=ctx.visible_sql(action, "x"),
        lock=sql.SQL(" FOR UPDATE OF x" if lock else ""),
    )
    await ctx.cur.execute(query, (path_id(action_id),))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Action not found")
    return row


def platform_of(request: Request) -> Platform:
    return Platform(request.app.state.platform)


async def _place(ctx: ActionsContext, platform: Platform, location_id: str) -> Place:
    found = await platform.place(ctx.tenant_id, location_id)
    if found is None or not found["active"]:
        raise ApiError(422, "unknown_location", "This location is not active in this tenant")
    return Place(
        company_id=found["company_id"],
        company_name=found["company_name"],
        location_id=found["location_id"],
        location_name=found["location_name"],
        time_zone=found["time_zone"],
    )


async def _from_submitted(ctx: ActionsContext, body: RaiseIn) -> tuple[Place, AuditRef] | None:
    """Plan A8: a submitted audit's details come from the service's own copy of it."""
    await ctx.cur.execute(
        "SELECT data, withdrawn FROM actions.audit_results WHERE audit_id = %s", (body.audit_id,)
    )
    copy = await ctx.cur.fetchone()
    if copy is None:
        return None
    data = copy["data"]
    if data.get("archived"):
        raise ApiError(409, "audit_archived", "Actions cannot be raised on an archived audit")
    if copy["withdrawn"]:
        return None  # reopened: in progress again, so treated as such
    texts = {q["id"]: q["text"] for q in data.get("failed_questions", [])}
    text = texts.get(body.question_id) or body.question_text
    if not text:
        raise ApiError(422, "question_text_required", "Give the question's text")
    place = Place(
        company_id=data["company_id"],
        company_name=data["company_name"],
        location_id=data["location_id"],
        location_name=data["location_name"],
        time_zone=data["time_zone"],
    )
    audit = AuditRef(
        audit_id=body.audit_id,
        question_id=body.question_id,
        question_text=text,
        checklist_id=data["checklist_id"],
        checklist_name=data.get("checklist_name"),
        version_id=data.get("version_id"),
        department_ids=list(data.get("department_ids", [])),
        report_no=data.get("report_no"),
        audit_date=datetime.fromisoformat(data["audit_date"]).date()
        if data.get("audit_date")
        else None,
    )
    return place, audit


async def _from_in_progress(
    ctx: ActionsContext, platform: Platform, body: RaiseIn
) -> tuple[Place, AuditRef]:
    """Plan A8: an audit in progress has no copy yet; its details come with the request and the
    caller's access covers them (checked by the caller of this function)."""
    needed = {
        "locationId": body.location_id,
        "checklistId": body.checklist_id,
        "versionId": body.version_id,
        "reportNo": body.report_no,
        "auditDate": body.audit_date,
        "questionText": body.question_text,
    }
    missing = [k for k, v in needed.items() if not v]
    if missing:
        raise ApiError(
            422,
            "audit_details_required",
            "Give the audit's details for an audit in progress",
            {"fields": missing},
        )
    place = await _place(ctx, platform, body.location_id)
    audit = AuditRef(
        audit_id=body.audit_id,
        question_id=body.question_id,
        question_text=body.question_text,
        checklist_id=body.checklist_id,
        checklist_name=body.checklist_name,
        version_id=body.version_id,
        department_ids=body.department_ids,
        report_no=body.report_no,
        audit_date=body.audit_date,
    )
    return place, audit


@router.post("/actions", response_model=ActionOut, status_code=201, summary="Raise an action")
async def create_action(ctx: Context, body: RaiseIn, request: Request) -> ActionOut:
    ctx.require(CREATE)
    platform = platform_of(request)
    audit: AuditRef | None = None
    if body.source == "ad_hoc":
        place = await _place(ctx, platform, body.location_id)
    else:
        found = await _from_submitted(ctx, body)
        place, audit = found or await _from_in_progress(ctx, platform, body)
    ctx.require_covered(
        CREATE,
        place.company_id,
        place.location_id,
        audit.checklist_id if audit else None,
        audit.department_ids if audit else [],
    )
    configuration = await matching.applying_configuration(
        ctx.cur, audit.checklist_id if audit else None, audit.department_ids if audit else []
    )
    if configuration is None:
        configuration = await ensure_default(
            ctx.cur,
            ctx.tenant_id,
            user_id=ctx.user_id,
            user_name=ctx.user_name,
            request_id=ctx.request_id,
        )
    draft = Draft(
        source=body.source,
        title=body.title or (audit.question_text if audit else ""),
        description=body.description,
        priority_id=body.priority_id,
        due_at=body.due_at,
        assignees=body.assignees,
        custom_fields=body.custom_fields,
    )
    raised = await raise_action(
        ctx.cur,
        platform,
        tenant_id=ctx.tenant_id,
        now=ctx.now,
        configuration=configuration,
        place=place,
        audit=audit,
        draft=draft,
        actor=Actor(ctx.user_id, ctx.user_name, ctx.request_id),
        strict=True,
    )
    return action_out(raised.row, raised.assignees, ctx.now)


@router.get("/actions/{action_id}", response_model=ActionOut, summary="One action")
async def get_action(ctx: Context, action_id: str) -> ActionOut:
    ctx.require(VIEW)
    row = await load(ctx, action_id)
    assignees = await assignees_of(ctx.cur, [row["id"]])
    return action_out(row, assignees[row["id"]], ctx.now)


@router.get(
    "/audits/{audit_id}/actions",
    response_model=list[ActionOut],
    summary="Actions raised on an audit's questions (FR-006-19)",
)
async def audit_actions(ctx: Context, audit_id: str) -> list[ActionOut]:
    ctx.require(VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT x.* FROM actions.actions x WHERE x.audit_id = %s AND NOT x.archived"
            " AND {visible} ORDER BY x.raised_at, x.id LIMIT 500"
        ).format(visible=ctx.visible_sql(VIEW, "x")),
        (path_id(audit_id, "Audit"),),
    )
    rows = await ctx.cur.fetchall()
    assignees = await assignees_of(ctx.cur, [r["id"] for r in rows])
    return [action_out(r, assignees[r["id"]], ctx.now) for r in rows]
