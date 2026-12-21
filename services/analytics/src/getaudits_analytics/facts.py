"""Fact copies from audit and action events (007 T8; FR-007-30; plan A3, A8, A19).

- `audit.started`: an in progress row (no score, no answers) so volume figures can include it
  when the tenant's settings say so (FR-007-05).
- `audit.submitted` and a restore (`audit.archived` with `archived` false): the audit is read
  again through the audits internal `submitted_audit`, which is the one source of its answers
  and checklist version; its rows are replaced. When the audit is no longer submitted (a later
  reopen already happened) its rows are removed instead, so the copy always follows the source.
- `audit.reopened` and an archive: the audit's rows are removed (answers go with them).
- `action.changed`: the latest state of the action; an event older than the stored row is
  ignored.

Every audit row records the time of the last applied event; an older event never undoes a newer
one.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date, datetime
from typing import Any

from getaudits_shared.checklist import (
    Content,
    incident_role,
    question_result,
    visible_questions,
    walk,
)
from getaudits_shared.events import Event
from getaudits_shared.field_types import CHOICE_TYPES, NUMERIC_TYPES
from psycopg import AsyncCursor

# The audits read: the submitted audit, or None when it is gone, reopened or archived.
ReadAudit = Callable[[str, str], Awaitable[dict[str, Any] | None]]
TEXT_LIMIT = 500


def _when(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


async def _stale(cur: AsyncCursor, audit_id: str, at: datetime) -> bool:
    """A newer event already set this audit's rows."""
    await cur.execute(
        "SELECT changed_at FROM analytics.audit_facts WHERE audit_id = %s", (audit_id,)
    )
    row = await cur.fetchone()
    return row is not None and row["changed_at"] > at


async def apply_started(cur: AsyncCursor, event: Event) -> None:
    d = event.data
    await cur.execute(
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, version_id,"
        " version_number, department_ids, checklist_tag_ids, auditor_id, auditor_name,"
        " audit_date, time_zone, started_at, occurrence_id, changed_at, person_seen_id,"
        " person_seen_name)"
        " VALUES (%s, %s, 'in_progress', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
        " %s, %s, %s, %s, %s, %s, %s)"
        # Only an in progress row is refreshed; a submitted one is never turned back.
        " ON CONFLICT (tenant_id, audit_id) DO UPDATE SET changed_at = excluded.changed_at"
        " WHERE analytics.audit_facts.status = 'in_progress'"
        " AND analytics.audit_facts.changed_at <= excluded.changed_at",
        (
            event.tenant_id,
            d["audit_id"],
            d["report_no"],
            d["company_id"],
            d.get("company_name"),
            d["location_id"],
            d.get("location_name"),
            d["checklist_id"],
            d.get("checklist_name"),
            d.get("version_id"),
            d.get("version_number"),
            list(d.get("department_ids") or []),
            list(d.get("tag_ids") or []),
            d.get("auditor_id"),
            d.get("auditor_name"),
            date.fromisoformat(d["audit_date"]),
            d["time_zone"],
            _when(d.get("started_at")),
            d.get("occurrence_id"),
            event.at,
            # 009 T21 (FR-009-26): the person seen, a filter.
            d.get("person_seen_id"),
            d.get("person_seen_name"),
        ),
    )


async def apply_approval(cur: AsyncCursor, event: Event) -> None:
    """009 T4 (FR-009-04): an audit's approval state. A later approval of the audit replaces an
    earlier one; within one approval, an end (approved, rejected, cancelled) is never undone by
    a late level event."""
    data = event.data
    if data.get("kind") != "audit":
        return
    status = data.get("outcome") or "pending"
    await cur.execute(
        "INSERT INTO analytics.approval_states AS s (tenant_id, audit_id, approval_id, status,"
        " changed_at) VALUES (%s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, audit_id) DO UPDATE SET approval_id = excluded.approval_id,"
        " status = excluded.status, changed_at = excluded.changed_at"
        " WHERE (s.approval_id = excluded.approval_id AND s.status = 'pending')"
        "    OR (s.approval_id <> excluded.approval_id AND s.changed_at <= excluded.changed_at)",
        (event.tenant_id, data["record_id"], data["approval_id"], status, event.at),
    )


async def remove_audit(cur: AsyncCursor, audit_id: str, at: datetime) -> None:
    await cur.execute(
        "DELETE FROM analytics.audit_facts WHERE audit_id = %s AND changed_at <= %s",
        (audit_id, at),
    )


def _text(value: object) -> str | None:
    if value is None or isinstance(value, list):
        return None
    text = str(value).strip()
    return text[:TEXT_LIMIT] or None


def answer_rows(content: Content, answers: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per visible, answered question in reading order (spec Data, answer_facts)."""
    values = {qid: (a or {}).get("value") for qid, a in answers.items()}
    sections = {p.question.id: p.section for p in walk(content)}
    rows = []
    for q in visible_questions(content, values):
        value = values.get(q.id)
        if value is None or value == [] or value == "":
            continue
        result = question_result(q, value, scoring=content.scoring)
        row: dict[str, Any] = {
            "question_id": q.id,
            "question_text": q.text[:2000],
            "section_id": sections[q.id].id,
            "section_title": sections[q.id].title,
            "question_type": q.type,
            "option_ids": [],
            "option_labels": [],
            "value_text": None,
            "value_number": None,
            "score": result.score,
            "max_score": result.max_score,
            "failed": result.failed,
            "not_applicable": result.not_applicable,
            "comment": _text((answers.get(q.id) or {}).get("note")),
        }
        if q.type in CHOICE_TYPES and isinstance(value, list):
            picked = [o for o in q.options if o.id in value]  # type: ignore[union-attr]
            row["option_ids"] = [o.id for o in picked]
            row["option_labels"] = [o.label for o in picked]
        elif q.type in NUMERIC_TYPES and isinstance(value, int | float):
            row["value_number"] = value
        else:
            row["value_text"] = _text(value)
        rows.append(row)
    return rows


def field_rows(setup: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """(field id, field name, value) per answered custom field value (007 T9): one per chosen
    option of a multiple choice; numbers as written; empty answers left out."""
    rows: dict[tuple[str, str], str] = {}
    for answer in setup:
        value = answer.get("value")
        values = value if isinstance(value, list) else [value]
        for one in values:
            if isinstance(one, bool) or one is None:
                continue
            if isinstance(one, float) and one.is_integer():
                one = int(one)
            text = str(one).strip()[:TEXT_LIMIT].strip()
            if text:
                rows[(answer["fieldId"], text)] = str(answer.get("fieldName") or "")[:200]
    return [(fid, name or "Field", text) for (fid, text), name in rows.items()]


def incident_fields(content: Content, answers: dict[str, Any]) -> dict[str, str | None]:
    """Label and option id of the category, severity and classification answers (plan A10)."""
    out: dict[str, str | None] = {}
    for role in ("category", "severity", "classification"):
        out[f"incident_{role}"] = out[f"incident_{role}_id"] = None
    if content.kind != "incident":
        return out
    for placed in walk(content):
        q = placed.question
        role = incident_role(q)
        if role is None:
            continue
        chosen = (answers.get(q.id) or {}).get("value")
        picked = [o for o in q.options if isinstance(chosen, list) and o.id in chosen]  # type: ignore[union-attr]
        if picked:
            out[f"incident_{role}"] = picked[0].label
            out[f"incident_{role}_id"] = picked[0].id
    return out


async def apply_submitted(cur: AsyncCursor, event: Event, read: ReadAudit) -> None:
    """Replace the audit's rows from the source (plan A8)."""
    audit_id = event.data["audit_id"]
    if await _stale(cur, audit_id, event.at):
        return
    found = await read(event.tenant_id, audit_id)
    await cur.execute("DELETE FROM analytics.audit_facts WHERE audit_id = %s", (audit_id,))
    if found is None:
        return
    audit, content = found["audit"], Content.model_validate(found["content"])
    answers = audit.get("answers") or {}
    location = audit["location"]
    incident = incident_fields(content, answers)
    await cur.execute(
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, version_id,"
        " version_number, checklist_kind, department_ids, checklist_tag_ids, auditor_id,"
        " auditor_name, audit_date, time_zone, started_at, submitted_at, occurrence_id,"
        " percentage, score, max_score, rating, failed_count, incident_category,"
        " incident_category_id, incident_severity, incident_severity_id,"
        " incident_classification, incident_classification_id, changed_at, person_seen_id,"
        " person_seen_name)"
        " VALUES (%(tenant)s, %(id)s, 'submitted', %(report_no)s, %(company_id)s,"
        " %(company_name)s, %(location_id)s, %(location_name)s, %(checklist_id)s,"
        " %(checklist_name)s, %(version_id)s, %(version_number)s, %(kind)s, %(departments)s,"
        " %(tags)s, %(auditor_id)s, %(auditor_name)s, %(audit_date)s, %(time_zone)s,"
        " %(started_at)s, %(submitted_at)s, %(occurrence_id)s, %(percentage)s, %(score)s,"
        " %(max_score)s, %(rating)s, %(failed_count)s, %(incident_category)s,"
        " %(incident_category_id)s, %(incident_severity)s, %(incident_severity_id)s,"
        " %(incident_classification)s, %(incident_classification_id)s, %(at)s,"
        " %(person_seen_id)s, %(person_seen_name)s)",
        {
            "tenant": event.tenant_id,
            "id": audit_id,
            "report_no": audit["reportNo"],
            "company_id": audit["companyId"],
            "company_name": audit.get("companyName"),
            "location_id": location["id"],
            "location_name": location.get("name"),
            "checklist_id": audit["checklistId"],
            "checklist_name": audit.get("checklistName"),
            "version_id": audit.get("versionId"),
            "version_number": audit.get("versionNumber"),
            "kind": content.kind,
            "departments": list(audit.get("departmentIds") or []),
            "tags": list(found.get("tag_ids") or []),
            "auditor_id": audit.get("auditorId"),
            "auditor_name": audit.get("auditorName"),
            "audit_date": date.fromisoformat(audit["auditDate"]),
            "time_zone": location["timeZone"],
            "started_at": _when(audit.get("startedAt")),
            "submitted_at": _when(audit.get("submittedAt")) or event.at,
            "occurrence_id": audit.get("occurrenceId"),
            "percentage": audit.get("percentage"),
            "score": audit.get("score"),
            "max_score": audit.get("maxScore"),
            "rating": audit.get("rating"),
            "failed_count": int(audit.get("failedCount") or 0),
            **incident,
            "at": event.at,
            "person_seen_id": audit.get("personSeenId"),
            "person_seen_name": audit.get("personSeenName"),
        },
    )
    for field_id, field_name, value in field_rows(audit.get("setup") or []):
        await cur.execute(
            "INSERT INTO analytics.audit_fields (tenant_id, audit_id, field_id, field_name,"
            " value_text) VALUES (%s, %s, %s, %s, %s)",
            (event.tenant_id, audit_id, field_id, field_name, value),
        )
    for row in answer_rows(content, answers):
        await cur.execute(
            "INSERT INTO analytics.answer_facts (tenant_id, audit_id, question_id, checklist_id,"
            " question_text, section_id, section_title, question_type, option_ids,"
            " option_labels, value_text, value_number, score, max_score, failed,"
            " not_applicable, comment) VALUES (%(tenant)s, %(audit)s, %(question_id)s,"
            " %(checklist)s, %(question_text)s, %(section_id)s, %(section_title)s,"
            " %(question_type)s, %(option_ids)s, %(option_labels)s, %(value_text)s,"
            " %(value_number)s, %(score)s, %(max_score)s, %(failed)s, %(not_applicable)s,"
            " %(comment)s)",
            {
                **row,
                "tenant": event.tenant_id,
                "audit": audit_id,
                "checklist": audit["checklistId"],
            },
        )


def third_party_domains(assignees: list[dict]) -> list[str]:
    """The email domains of third party assignees (those with an email and no person id),
    lower case, each once (009 T11; FR-009-15)."""
    out: list[str] = []
    for a in assignees:
        email = a.get("email") if not a.get("user_id") else None
        if not isinstance(email, str) or "@" not in email:
            continue
        domain = email.rsplit("@", 1)[1].strip().lower()[:253]
        if domain and domain not in out:
            out.append(domain)
    return out[:50]


async def apply_action(cur: AsyncCursor, event: Event) -> None:
    d = event.data
    assignees = d.get("assignees") or []
    raised = _when(d.get("raised_at")) or event.at
    await cur.execute(
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status,"
        " priority, due_at, time_zone, company_id, company_name, location_id, location_name,"
        " checklist_id, checklist_name, audit_id, report_no, question_id, assignee_ids,"
        " assignee_names, raised_at, closed_at, repeat, pending_due_at, archived, changed_at,"
        " third_party_domains)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
        " %s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, action_id) DO UPDATE SET number = excluded.number,"
        " title = excluded.title, status = excluded.status, priority = excluded.priority,"
        " due_at = excluded.due_at, time_zone = excluded.time_zone,"
        " company_id = excluded.company_id, company_name = excluded.company_name,"
        " location_id = excluded.location_id, location_name = excluded.location_name,"
        " checklist_id = excluded.checklist_id, checklist_name = excluded.checklist_name,"
        " audit_id = excluded.audit_id, report_no = excluded.report_no,"
        " question_id = excluded.question_id, assignee_ids = excluded.assignee_ids,"
        " assignee_names = excluded.assignee_names, raised_at = excluded.raised_at,"
        " closed_at = excluded.closed_at, repeat = excluded.repeat,"
        " pending_due_at = excluded.pending_due_at, archived = excluded.archived,"
        " changed_at = excluded.changed_at, third_party_domains = excluded.third_party_domains"
        " WHERE analytics.action_facts.changed_at <= excluded.changed_at",
        (
            event.tenant_id,
            d["action_id"],
            d["number"],
            d.get("title"),
            d["status"],
            d.get("priority"),
            _when(d.get("due_at")),
            d.get("time_zone"),
            d.get("company_id"),
            d.get("company_name"),
            d.get("location_id"),
            d.get("location_name"),
            d.get("checklist_id"),
            d.get("checklist_name"),
            d.get("audit_id"),
            d.get("report_no"),
            d.get("question_id"),
            [a["user_id"] for a in assignees if a.get("user_id")],
            [a.get("name") or "" for a in assignees],
            raised,
            _when(d.get("closed_at")),
            d.get("repeat_of") is not None,
            _when(d.get("pending_due_at")),
            bool(d.get("archived", False)),
            event.at,
            third_party_domains(assignees),
        ),
    )
