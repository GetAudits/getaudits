"""Raising an action (006 T7; FR-006-01 to 07, FR-006-20; BR-006-01, 04; plan A8 to A10).

One function raises every action, whether a person raises it (`strict`: a problem is refused
with a 422 naming it) or the consumer raises it for a failed answer (`strict` off: the action is
still raised, with what can be used, and the activity log says what was left out).

Order: duplicate rule, priority, repeat detection (which may raise the priority one level; the
first priority choice is the highest), due date from the final priority unless one was given,
assignees (chosen, else the matching rule), custom fields, then the number, the rows, the
activity log and `action.changed`.
"""

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from getaudits_shared import outbox
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from getaudits_actions import matching, media
from getaudits_actions.platform import Platform
from getaudits_actions.schemas import Assignee, PriorityChoice, Settings

PRODUCER = "actions"
OPEN, IN_PROGRESS, SUBMITTED, REJECTED, CLOSED = 1, 2, 3, 4, 5
STATUS_NAMES = {
    OPEN: "open",
    IN_PROGRESS: "in_progress",
    SUBMITTED: "submitted",
    REJECTED: "rejected",
    CLOSED: "closed",
}
UNITS = {"hours": timedelta(hours=1), "days": timedelta(days=1), "weeks": timedelta(weeks=1)}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class Place:
    company_id: str
    company_name: str
    location_id: str
    location_name: str
    time_zone: str


@dataclass
class AuditRef:
    audit_id: str
    question_id: str
    question_text: str
    checklist_id: str
    checklist_name: str | None
    version_id: str | None
    department_ids: list[str]
    report_no: str | None
    audit_date: date | None


@dataclass
class Actor:
    user_id: str | None
    name: str
    request_id: str | None = None


@dataclass
class Draft:
    source: str  # audit, ad_hoc, automatic or schedule
    title: str
    description: str = ""
    priority_id: str | None = None
    due_at: datetime | None = None
    assignees: list[Assignee] | None = None  # None: take them from the matching rule
    custom_fields: dict[str, Any] = field(default_factory=dict)
    # 009 T23: the schedule and due date an action schedule raised this for.
    schedule_id: str | None = None
    scheduled_for: date | None = None


@dataclass
class Raised:
    row: dict[str, Any] | None
    assignees: list[dict[str, Any]]
    duplicate: dict[str, Any] | None = None  # the open action that stopped this one, if any


class Problems:
    """Collects what a strict raise refuses, so one 422 names every missing item."""

    def __init__(self, strict: bool) -> None:
        self.strict = strict
        self.notes: list[str] = []

    def refuse(self, code: str, message: str, details: Any = None) -> None:
        if self.strict:
            raise ApiError(422, code, message, details)
        self.notes.append(code)


async def next_number(cur: AsyncCursor, tenant_id: str) -> str:
    """ACT- and at least six digits, one sequence per tenant (FR-006-07)."""
    await cur.execute(
        "INSERT INTO actions.counters (tenant_id, next) VALUES (%s, 2)"
        " ON CONFLICT (tenant_id) DO UPDATE SET next = actions.counters.next + 1"
        " RETURNING next - 1 AS number",
        (tenant_id,),
    )
    return f"ACT-{(await cur.fetchone())['number']:06d}"


async def open_action_for(cur: AsyncCursor, audit_id: str, question_id: str) -> dict | None:
    await cur.execute(
        "SELECT id, number FROM actions.actions WHERE audit_id = %s AND question_id = %s"
        " AND status <> %s AND NOT archived ORDER BY raised_at DESC LIMIT 1",
        (audit_id, question_id, CLOSED),
    )
    return await cur.fetchone()


async def earlier_action(
    cur: AsyncCursor, settings: Settings, audit: AuditRef, location_id: str, now: datetime
) -> dict | None:
    """Plan A10: the latest earlier action for the same question at the same place, from
    another audit, within the window (days, or the last N submitted audits there)."""
    rules = settings.repeat_detection_rules
    if rules.window_mode == "days":
        await cur.execute(
            "SELECT id, priority_key FROM actions.actions WHERE checklist_id = %s"
            " AND question_id = %s AND location_id = %s AND NOT archived"
            " AND audit_id IS DISTINCT FROM %s AND raised_at >= %s"
            " ORDER BY raised_at DESC, id LIMIT 1",
            (
                audit.checklist_id,
                audit.question_id,
                location_id,
                audit.audit_id,
                now - timedelta(days=rules.window_days),
            ),
        )
        return await cur.fetchone()
    await cur.execute(
        "SELECT a.id, a.priority_key FROM actions.actions a WHERE a.checklist_id = %s"
        " AND a.question_id = %s AND a.location_id = %s AND NOT a.archived"
        " AND a.audit_id IN (SELECT r.audit_id FROM actions.audit_results r"
        "   WHERE r.checklist_id = %s AND r.location_id = %s AND NOT r.withdrawn"
        "   AND r.audit_id <> %s ORDER BY r.submitted_at DESC LIMIT %s)"
        " ORDER BY a.raised_at DESC, a.id LIMIT 1",
        (
            audit.checklist_id,
            audit.question_id,
            location_id,
            audit.checklist_id,
            location_id,
            audit.audit_id,
            rules.window_audits,
        ),
    )
    return await cur.fetchone()


def _choice(settings: Settings, priority_id: str | None, problems: Problems) -> PriorityChoice:
    if priority_id is None:
        return settings.default_priority()
    for choice in settings.priority_choices:
        if choice.id == priority_id:
            return choice
    problems.refuse("unknown_priority", "This priority is not one of the configuration's choices")
    return settings.default_priority()


def _higher(settings: Settings, choice: PriorityChoice) -> PriorityChoice:
    index = settings.priority_choices.index(choice)
    return settings.priority_choices[max(index - 1, 0)]


async def _assignees(
    cur: AsyncCursor,
    platform: Platform,
    tenant_id: str,
    settings: Settings,
    draft: Draft,
    audit: AuditRef | None,
    place: Place,
    problems: Problems,
) -> list[dict[str, Any]]:
    rules = settings.assignment_rules
    chosen = draft.assignees is not None
    if chosen and not rules.create_assignees_while_raising:
        problems.refuse(
            "assignees_from_rules", "This configuration takes assignees from assignee rules"
        )
        chosen = False
    if chosen:
        wanted = list(draft.assignees or [])
    else:
        rule = await matching.matching_rule(
            cur, audit.checklist_id if audit else None, place.location_id
        )
        wanted = [Assignee.model_validate(a) for a in rule["assignees"]] if rule else []
    strict_here = chosen  # what a rule names is used as far as it can be, never refused
    if any(a.email for a in wanted) and not rules.allow_independent_actions:
        if strict_here:
            problems.refuse(
                "third_party_not_allowed", "This configuration does not allow third parties"
            )
        wanted = [a for a in wanted if a.user_id]
    if len(wanted) > 1 and not rules.allow_multiple_assignees:
        if strict_here:
            problems.refuse("one_assignee_only", "This configuration allows one assignee")
        wanted = wanted[:1]
    people = await platform.people(tenant_id, [a.user_id for a in wanted if a.user_id])
    missing = [a.user_id for a in wanted if a.user_id and a.user_id not in people]
    if missing and strict_here:
        problems.refuse(
            "unknown_assignee",
            "Assignees must be active people in this tenant",
            {"userIds": missing},
        )
    result: list[dict[str, Any]] = []
    for a in wanted:
        if a.user_id:
            if a.user_id in people:
                result.append(
                    {"user_id": a.user_id, "email": None, "name": people[a.user_id]["name"]}
                )
        else:
            result.append({"user_id": None, "email": a.email, "name": a.name})
    if not result and not rules.allow_creating_without_assignee:
        problems.refuse("assignee_required", "Choose who works this action")
    return result


def _check_value(definition: dict[str, Any], value: Any) -> bool:
    kind = definition["field_type"]
    if kind == "text":
        return isinstance(value, str) and len(value) <= 1000
    if kind == "number":
        return (
            isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
        )
    if kind == "email":
        return isinstance(value, str) and bool(EMAIL.match(value)) and len(value) <= 254
    if kind == "single_choice":
        return isinstance(value, str) and value in definition["options"]
    if kind == "multi_choice":
        return (
            isinstance(value, list)
            and len(set(map(str, value))) == len(value)
            and all(isinstance(v, str) and v in definition["options"] for v in value)
        )
    return False


def _blank(value: Any) -> bool:
    return value is None or value == "" or value == []


async def _custom_fields(
    platform: Platform,
    tenant_id: str,
    settings: Settings,
    values: dict[str, Any],
    problems: Problems,
) -> dict[str, Any]:
    allowed = set(settings.custom_fields)
    unknown = sorted(k for k in values if k not in allowed)
    if unknown:
        problems.refuse(
            "unknown_custom_fields",
            "These fields are not part of this configuration",
            {"fields": unknown},
        )
    given = {k: v for k, v in values.items() if k in allowed and not _blank(v)}
    if not given:
        return {}
    definitions = await platform.custom_fields(tenant_id, list(given))
    bad = sorted(
        k
        for k, v in given.items()
        if k not in definitions
        or not definitions[k]["active"]
        or not _check_value(definitions[k], v)
    )
    if bad:
        problems.refuse("invalid_custom_fields", "Some field values are not valid", {"fields": bad})
    return {k: v for k, v in given.items() if k not in bad}


async def raise_action(
    cur: AsyncCursor,
    platform: Platform,
    *,
    tenant_id: str,
    now: datetime,
    configuration: dict[str, Any],
    place: Place,
    audit: AuditRef | None,
    draft: Draft,
    actor: Actor,
    strict: bool,
) -> Raised:
    settings = Settings.model_validate(configuration["payload"])
    problems = Problems(strict)

    duplicate_of = None
    if audit is not None:
        existing = await open_action_for(cur, audit.audit_id, audit.question_id)
        if existing is not None:
            if settings.duplicate_rules.mode_on_existing_action == "skip":
                if strict:
                    raise ApiError(
                        409,
                        "duplicate_action",
                        f"{existing['number']} is still open for this question",
                        {"actionId": existing["id"]},
                    )
                return Raised(row=None, assignees=[], duplicate=existing)
            duplicate_of = existing["id"]

    choice = _choice(settings, draft.priority_id, problems) if settings.use_priority else None
    repeat_of = None
    if audit is not None and settings.repeat_detection_rules.enabled:
        earlier = await earlier_action(cur, settings, audit, place.location_id, now)
        if earlier is not None:
            repeat_of = earlier["id"]
            if choice is not None and settings.repeat_detection_rules.raise_priority_on_repeat:
                choice = _higher(settings, choice)

    due_at = None
    if settings.include_due_date:
        if draft.due_at is not None:
            if draft.due_at <= now:
                problems.refuse("due_in_past", "The due date must be in the future")
            else:
                due_at = draft.due_at
        if due_at is None and choice is not None:
            due_at = now + choice.due_in_value * UNITS[choice.due_in_unit]

    assignees = await _assignees(cur, platform, tenant_id, settings, draft, audit, place, problems)
    custom = await _custom_fields(platform, tenant_id, settings, draft.custom_fields, problems)

    mandatory = set(settings.mandatory_fields)
    missing: list[str] = []
    if "description" in mandatory and not draft.description.strip():
        missing.append("description")
    if "due_date" in mandatory and settings.include_due_date and due_at is None:
        missing.append("due_date")
    if "assignees" in mandatory and not assignees:
        missing.append("assignees")
    missing += sorted(f for f in mandatory & set(settings.custom_fields) if f not in custom)
    if missing and strict:
        raise ApiError(422, "missing_fields", "Fill in the required fields", {"fields": missing})

    action_id = new_id()
    number = await next_number(cur, tenant_id)
    await cur.execute(
        "INSERT INTO actions.actions (id, tenant_id, number, configuration_id,"
        " configuration_version, action_type, title, description, source, priority_key,"
        " priority_label, priority_colour, due_at, time_zone, company_id, company_name,"
        " location_id, location_name, checklist_id, checklist_name, version_id, department_ids,"
        " audit_id, report_no, audit_date, question_id, question_text, repeat_of, duplicate_of,"
        " raised_by, raised_by_name, raised_at, custom_fields, schedule_id, scheduled_for)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
        " %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            action_id,
            tenant_id,
            number,
            configuration["id"],
            configuration["version"],
            configuration["action_type"],
            draft.title[:200],
            draft.description,
            draft.source,
            choice.id if choice else None,
            choice.label if choice else None,
            choice.color if choice else None,
            due_at,
            place.time_zone,
            place.company_id,
            place.company_name,
            place.location_id,
            place.location_name,
            audit.checklist_id if audit else None,
            audit.checklist_name if audit else None,
            audit.version_id if audit else None,
            audit.department_ids if audit else [],
            audit.audit_id if audit else None,
            audit.report_no if audit else None,
            audit.audit_date if audit else None,
            audit.question_id if audit else None,
            audit.question_text if audit else None,
            repeat_of,
            duplicate_of,
            actor.user_id,
            actor.name,
            now,
            Jsonb(custom),
            draft.schedule_id,
            draft.scheduled_for,
        ),
    )
    row = await cur.fetchone()
    for a in assignees:
        await cur.execute(
            "INSERT INTO actions.action_assignees (id, tenant_id, action_id, user_id, email, name)"
            " VALUES (%s, %s, %s, %s, %s, %s)",
            (new_id(), tenant_id, action_id, a["user_id"], a["email"], a["name"]),
        )
    await cur.execute(
        "UPDATE actions.configurations SET last_used_at = %s WHERE id = %s",
        (now, configuration["id"]),
    )
    after = {
        "number": number,
        "source": draft.source,
        "priority": choice.label if choice else None,
        "dueAt": due_at.isoformat() if due_at else None,
        "assignees": [a["name"] for a in assignees],
        "repeatOf": repeat_of,
        "duplicateOf": duplicate_of,
        "configurationVersion": configuration["version"],
    }
    if draft.schedule_id:
        after["scheduleId"] = draft.schedule_id
        after["scheduledFor"] = draft.scheduled_for.isoformat() if draft.scheduled_for else None
    if problems.notes:
        after["leftOut"] = problems.notes
    await write_activity(
        cur,
        tenant_id=tenant_id,
        user_id=actor.user_id,
        action="raise",
        entity_type="action",
        entity_id=action_id,
        before=None,
        after=after,
        request_id=actor.request_id,
        schema="actions",
        user_name=actor.name,
    )
    await send_changed(cur, row, assignees, "raised", actor)
    return Raised(row=row, assignees=assignees)


def event_data(row: dict[str, Any], assignees: list[dict[str, Any]]) -> dict[str, Any]:
    """What notifications and reports read from `action.changed` (plan A2)."""
    return {
        "action_id": row["id"],
        "number": row["number"],
        "title": row["title"],
        "status": STATUS_NAMES[row["status"]],
        "archived": row["archived"],
        "source": row["source"],
        "action_type": row["action_type"],
        "priority": row["priority_label"],
        "due_at": row["due_at"].isoformat() if row["due_at"] else None,
        "raised_at": row["raised_at"].isoformat(),
        "closed_at": row["closed_at"].isoformat() if row["closed_at"] else None,
        "time_zone": row["time_zone"],
        "company_id": row["company_id"],
        "company_name": row["company_name"],
        "location_id": row["location_id"],
        "location_name": row["location_name"],
        "checklist_id": row["checklist_id"],
        "checklist_name": row["checklist_name"],
        "audit_id": row["audit_id"],
        "report_no": row["report_no"],
        "question_id": row["question_id"],
        "raised_by": row["raised_by"],
        "raised_by_name": row["raised_by_name"],
        "repeat_of": row["repeat_of"],
        "assignees": [
            {"user_id": a["user_id"], "email": a["email"], "name": a["name"]} for a in assignees
        ],
    }


async def send_changed(
    cur: AsyncCursor,
    row: dict[str, Any],
    assignees: list[dict[str, Any]],
    change: str,
    actor: Actor,
    extra: dict[str, Any] | None = None,
) -> None:
    # 007 plan A3: the requested date of a pending extension, for the analytics dashboards.
    await cur.execute(
        "SELECT requested_due_at FROM actions.extensions"
        " WHERE action_id = %s AND status = 'pending'",
        (row["id"],),
    )
    pending = await cur.fetchone()
    await outbox.enqueue(
        cur,
        "actions",
        "action.changed",
        {
            **event_data(row, assignees),
            "pending_due_at": pending["requested_due_at"].isoformat() if pending else None,
            "change": change,
            "user_id": actor.user_id,
            "user_name": actor.name,
            **(extra or {}),
        },
        producer=PRODUCER,
    )
    # 009 T7: the action's files follow it in the media gallery (status, archive).
    if change not in media.QUIET:
        await media.send_action(cur, row)
