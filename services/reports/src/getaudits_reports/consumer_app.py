"""Consumer app for the reports consumer function (006 T18; plan A2, A14; BR-006-05).

An SQS event source delivers audit and action events, each applied once (the shared inbox) in
the event's tenant transaction. Every copy records the time of the last applied event, so a late
older event never undoes a newer one.

- `audit.submitted`: keep a copy of the submission (scores, place, auditor); a resubmission
  after a reopen makes the copy current again. Then make the report PDF, store it and enqueue
  `report.ready` (T20, `make.Reporter`).
- `audit.reopened`: the copy and every report of the audit are withdrawn (BR-006-05); a report
  made again after the next submission is a new version.
- `audit.archived`: the copy is withdrawn, or put back on restore (`archived` false).
- `action.changed`: keep the latest state of the action for summaries and report actions.
- `report.settings_changed` (T21, from this service): make the current PDFs that use the changed
  settings again, without sending them out; in batches, each batch enqueueing the next, and
  skipped when the settings changed again since (the newer change makes them).

    uvicorn getaudits_reports.consumer_app:app     GETAUDITS_DATABASE_URL from the environment,
                                                  GETAUDITS_AUDITS_FUNCTION or _INVOKE_URL, the
                                                  report store and link key (make.FilesSettings)
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import FastAPI
from getaudits_shared import outbox
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from getaudits_reports.make import PRODUCER, Reporter

CLOSED = "closed"
REMAKE_BATCH = 25


def _when(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


async def submitted(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    await cur.execute(
        "INSERT INTO reports.audit_results (tenant_id, audit_id, checklist_id, company_id,"
        " location_id, department_ids, auditor_id, report_no, audit_date, submitted_at,"
        " percentage, rating, failed_count, data, changed_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, audit_id) DO UPDATE SET checklist_id = excluded.checklist_id,"
        " company_id = excluded.company_id, location_id = excluded.location_id,"
        " department_ids = excluded.department_ids, auditor_id = excluded.auditor_id,"
        " report_no = excluded.report_no, audit_date = excluded.audit_date,"
        " submitted_at = excluded.submitted_at, percentage = excluded.percentage,"
        " rating = excluded.rating, failed_count = excluded.failed_count, data = excluded.data,"
        " reopened = false, changed_at = excluded.changed_at, received_at = now()"
        " WHERE reports.audit_results.changed_at <= excluded.changed_at",
        (
            event.tenant_id,
            data["audit_id"],
            data["checklist_id"],
            data["company_id"],
            data["location_id"],
            list(data.get("department_ids") or []),
            data.get("auditor_id"),
            data["report_no"],
            date.fromisoformat(data["audit_date"]),
            _when(data["submitted_at"]),
            data.get("percentage"),
            data.get("rating"),
            int(data.get("failed_count") or 0),
            Jsonb(data),
            event.at,
        ),
    )


async def reopened(cur: AsyncCursor, event: Event) -> None:
    await cur.execute(
        "UPDATE reports.audit_results SET reopened = true, changed_at = %s"
        " WHERE audit_id = %s AND changed_at <= %s",
        (event.at, event.data["audit_id"], event.at),
    )
    if cur.rowcount:
        await cur.execute(
            "UPDATE reports.reports SET withdrawn = true WHERE audit_id = %s",
            (event.data["audit_id"],),
        )


async def archived(cur: AsyncCursor, event: Event) -> None:
    await cur.execute(
        "UPDATE reports.audit_results SET archived = %s, changed_at = %s"
        " WHERE audit_id = %s AND changed_at <= %s",
        (bool(event.data.get("archived", True)), event.at, event.data["audit_id"], event.at),
    )


async def action_changed(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    status = data["status"]
    closed_at = event.at if status == CLOSED else None
    await cur.execute(
        "INSERT INTO reports.action_facts (tenant_id, action_id, number, status, archived,"
        " priority, due_at, company_id, location_id, checklist_id, audit_id, closed_at, data,"
        " changed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, action_id) DO UPDATE SET number = excluded.number,"
        " status = excluded.status, archived = excluded.archived, priority = excluded.priority,"
        " due_at = excluded.due_at, company_id = excluded.company_id,"
        " location_id = excluded.location_id, checklist_id = excluded.checklist_id,"
        " audit_id = excluded.audit_id,"
        # A closed action keeps the time it first closed; a reopened one clears it.
        " closed_at = CASE WHEN excluded.status <> 'closed' THEN NULL"
        " ELSE coalesce(reports.action_facts.closed_at, excluded.closed_at) END,"
        " data = excluded.data, changed_at = excluded.changed_at"
        " WHERE reports.action_facts.changed_at <= excluded.changed_at",
        (
            event.tenant_id,
            data["action_id"],
            data["number"],
            status,
            bool(data.get("archived", False)),
            data.get("priority"),
            _when(data.get("due_at")),
            data.get("company_id"),
            data.get("location_id"),
            data.get("checklist_id"),
            data.get("audit_id"),
            closed_at,
            Jsonb(data),
            event.at,
        ),
    )


async def _settings_current(cur: AsyncCursor, checklist_id: str | None, version: int) -> bool:
    if checklist_id:
        await cur.execute(
            "SELECT version FROM reports.settings WHERE checklist_id = %s", (checklist_id,)
        )
    else:
        await cur.execute("SELECT version FROM reports.settings WHERE checklist_id IS NULL")
    row = await cur.fetchone()
    return row is not None and row["version"] == version


async def _affected(cur: AsyncCursor, checklist_id: str | None, after: str | None) -> list[str]:
    """Current copies whose reports use the changed settings, after `after`, in id order."""
    if checklist_id:
        await cur.execute(
            "SELECT audit_id FROM reports.audit_results WHERE NOT withdrawn"
            " AND checklist_id = %s AND audit_id > %s ORDER BY audit_id LIMIT %s",
            (checklist_id, after or "", REMAKE_BATCH),
        )
    else:
        await cur.execute(
            "SELECT audit_id FROM reports.audit_results c WHERE NOT withdrawn AND audit_id > %s"
            " AND NOT EXISTS (SELECT 1 FROM reports.settings s WHERE NOT s.archived"
            " AND s.checklist_id = c.checklist_id) ORDER BY audit_id LIMIT %s",
            (after or "", REMAKE_BATCH),
        )
    return [r["audit_id"] for r in await cur.fetchall()]


def make_handlers(reporter: Reporter | None) -> dict[str, Handler]:
    """The handlers; without a reporter only the copies are kept (tests of the copies)."""

    async def submitted_and_report(cur: AsyncCursor, event: Event) -> None:
        await submitted(cur, event)
        if reporter is not None:
            await reporter.make(cur, event.tenant_id, event.data["audit_id"], event.at)

    async def settings_changed(cur: AsyncCursor, event: Event) -> None:
        data = event.data
        checklist_id, version = data.get("checklist_id"), int(data["version"])
        if reporter is None or not await _settings_current(cur, checklist_id, version):
            return
        audit_ids = await _affected(cur, checklist_id, data.get("after"))
        for audit_id in audit_ids:
            await reporter.make(cur, event.tenant_id, audit_id, event.at, announce=False)
        if len(audit_ids) == REMAKE_BATCH:
            await outbox.enqueue(
                cur,
                "reports",
                "report.settings_changed",
                {**data, "after": audit_ids[-1]},
                producer=PRODUCER,
                at=event.at,
            )

    return {
        "audit.submitted": submitted_and_report,
        "audit.reopened": reopened,
        "audit.archived": archived,
        "action.changed": action_changed,
        "report.settings_changed": settings_changed,
    }


def create_reports_consumer_app(reporter: Reporter | None, **kwargs: Any) -> FastAPI:
    return create_consumer_app("reports", make_handlers(reporter), **kwargs)


HANDLERS = make_handlers(None)
app = create_reports_consumer_app(Reporter.from_settings())
