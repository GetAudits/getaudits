"""Timed notifications work (006 T25; FR-006-35, 36; plan A13).

The consumer keeps a copy of each action from `action.changed` (`keep_action`): its state, due
time, scope ids and when it last moved (a status change). Every 15 minutes the sweeper runs, per
tenant with work (`tenants_with_sweep_work`):

- in-app items older than 90 days are removed (FR-006-36);
- each enabled custom notification on actions with the trigger "overdue by more than N days"
  tells its recipients once per action and due date when the action is still open N days after
  its due time; with an escalation, its second recipient list is told once when the action then
  has not moved for the escalation's hours (FR-006-35).

The delivery log's once-per-event index keeps each of those to one delivery per person, however
often the timer runs. Department scope does not apply to actions, which carry no departments.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from psycopg import AsyncCursor

from getaudits_notifications.notices import Notifier, absolute, in_scope, message
from getaudits_notifications.send import ItemText, Notice

ITEMS_KEPT = timedelta(days=90)
BATCH = 500


async def keep_action(cur: AsyncCursor, tenant_id: str, data: dict[str, Any], at: datetime):
    """Upsert the action's copy from `action.changed`; an older event never overwrites a newer
    one, and only a status change (or the first sight) counts as moving."""
    assignees = [a["user_id"] for a in data.get("assignees") or [] if a.get("user_id")]
    await cur.execute(
        "INSERT INTO notifications.action_copies AS c (tenant_id, action_id, number, title,"
        " status, archived, due_at, time_zone, company_id, location_id, location_name,"
        " checklist_id, assignee_ids, moved_at, updated_at)"
        " VALUES (%(tenant)s, %(id)s, %(number)s, %(title)s, %(status)s, %(archived)s,"
        " %(due)s, %(tz)s, %(company)s, %(location)s, %(location_name)s, %(checklist)s,"
        " %(assignees)s, %(at)s, %(at)s)"
        " ON CONFLICT (tenant_id, action_id) DO UPDATE SET number = EXCLUDED.number,"
        " title = EXCLUDED.title, status = EXCLUDED.status, archived = EXCLUDED.archived,"
        " due_at = EXCLUDED.due_at, time_zone = EXCLUDED.time_zone,"
        " company_id = EXCLUDED.company_id, location_id = EXCLUDED.location_id,"
        " location_name = EXCLUDED.location_name, checklist_id = EXCLUDED.checklist_id,"
        " assignee_ids = EXCLUDED.assignee_ids,"
        " moved_at = CASE WHEN c.status <> EXCLUDED.status THEN EXCLUDED.moved_at"
        "   ELSE c.moved_at END,"
        " updated_at = EXCLUDED.updated_at"
        " WHERE c.updated_at <= EXCLUDED.updated_at",
        {
            "tenant": tenant_id,
            "id": data["action_id"],
            "number": str(data.get("number") or "")[:40],
            "title": str(data.get("title") or "")[:300],
            "status": str(data.get("status") or "open")[:40],
            "archived": bool(data.get("archived")),
            "due": data.get("due_at"),
            "tz": data.get("time_zone"),
            "company": data.get("company_id"),
            "location": data.get("location_id"),
            "location_name": (data.get("location_name") or None)
            and str(data["location_name"])[:200],
            "checklist": data.get("checklist_id"),
            "assignees": assignees,
            "at": at,
        },
    )


async def tenants_with_work(cur: AsyncCursor, now: datetime) -> list[str]:
    await cur.execute("SELECT notifications.tenants_with_sweep_work(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


async def _sent(cur: AsyncCursor, key: str, event_id: str) -> bool:
    await cur.execute(
        "SELECT 1 FROM notifications.deliveries WHERE key = %s AND event_id = %s LIMIT 1",
        (key, event_id),
    )
    return await cur.fetchone() is not None


async def _tell(
    notifier: Notifier,
    cur: AsyncCursor,
    tenant_id: str,
    rule: dict[str, Any],
    action: dict[str, Any],
    recipients: dict[str, Any],
    event_id: str,
    title: str,
    now: datetime,
) -> int:
    key = f"custom:{rule['id']}"
    if await _sent(cur, key, event_id):
        return 0
    people = await notifier.platform.people(
        tenant_id,
        users=recipients.get("users"),
        roles=recipients.get("roles"),
        location_id=action["location_id"],
        hierarchy_level=recipients.get("hierarchy_level"),
    )
    where = action["location_name"] or "no location"
    due = action["due_at"].isoformat() if action["due_at"] else ""
    lines = [
        f"{action['number']} {action['title']} at {where}".strip(),
        f"Due {due} ({action['time_zone'] or 'UTC'})",
    ]
    link = f"/actions/{action['action_id']}"
    notice = Notice(
        event_id=event_id,
        key=key,
        feature="actions",
        name=rule["name"],
        channels=tuple(rule["channels"]),
        item=ItemText(title=title, body=lines[0], link=link),
        email=message(title, lines, absolute(notifier.origin, link)),
    )
    result = await notifier.sender.deliver(cur, tenant_id, notice, people, now)
    return result.in_app + result.emails + result.skipped + result.failed


async def sweep_tenant(notifier: Notifier, cur: AsyncCursor, now: datetime) -> int:
    """One tenant's run, inside its transaction; returns how many deliveries and removals."""
    await cur.execute("SELECT current_setting('app.tenant_id', true) AS tenant")
    tenant_id = (await cur.fetchone())["tenant"]
    await cur.execute("DELETE FROM notifications.items WHERE created_at < %s", (now - ITEMS_KEPT,))
    done = cur.rowcount or 0
    await cur.execute(
        "SELECT id, name, trigger, scope, recipients, channels, escalation"
        " FROM notifications.custom_notifications"
        " WHERE feature = 'actions' AND enabled AND NOT archived ORDER BY created_at, id"
    )
    rules = [r for r in await cur.fetchall() if (r["trigger"] or {}).get("type") == "overdue_days"]
    for rule in rules:
        days = int(rule["trigger"].get("days") or 0)
        if days < 1:
            continue
        await cur.execute(
            "SELECT action_id, number, title, due_at, time_zone, company_id, location_id,"
            " location_name, checklist_id, moved_at FROM notifications.action_copies"
            " WHERE status <> 'closed' AND NOT archived AND due_at IS NOT NULL"
            "   AND due_at + make_interval(days => %s) <= %s"
            " ORDER BY due_at, action_id LIMIT %s",
            (days, now, BATCH),
        )
        scope = {k: v for k, v in (rule["scope"] or {}).items() if k != "department_ids"}
        for action in await cur.fetchall():
            if not in_scope(scope, action):
                continue
            stamp = int(action["due_at"].timestamp())
            fired_at = action["due_at"] + timedelta(days=days)
            done += await _tell(
                notifier,
                cur,
                tenant_id,
                rule,
                action,
                rule["recipients"] or {},
                f"od-{action['action_id']}-{stamp}",
                f"{rule['name']}: {action['number']} {action['title']}".strip(),
                now,
            )
            escalation = rule["escalation"]
            if not escalation:
                continue
            since = max(fired_at, action["moved_at"])
            if since + timedelta(hours=int(escalation["after_hours"])) > now:
                continue
            done += await _tell(
                notifier,
                cur,
                tenant_id,
                rule,
                action,
                escalation.get("recipients") or {},
                f"es-{action['action_id']}-{stamp}",
                f"Escalated: {rule['name']}: {action['number']} {action['title']}".strip(),
                now,
            )
    return done
