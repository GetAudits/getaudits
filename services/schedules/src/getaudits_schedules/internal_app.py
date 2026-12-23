"""Schedules internal function for analytics (007 T5; FR-007-37; plan A5).

Only the analytics function may invoke it; it is never part of the API. Operations run in the
caller's tenant as `schedules_app`, so row-level security keeps them inside that tenant.
Archived occurrences are left out.

- `occurrence_counts` (`from`, `to`: local dates, at most 366 days apart; `group_by`: location,
  checklist or none; `bucket`: day, week (from Monday), month or none; optional `location_ids`,
  `checklist_ids`; optional `scope`, the caller's grant capsules, applied with the same rule as
  the schedules API, 007 T10): rows of planned, completed on time (completed before the
  occurrence's end), completed late, missed (worked out from the clock as the list does) and
  skipped.
- `upcoming` (`user_id`, `days` 1 to 14, `limit` 1 to 50, default 10): the user's to-do and in
  progress occurrences that have not ended and start within `days`, soonest first, with `total`,
  the number of matches before the limit (015, review of #535).
- `unscheduled` (`checklist_ids`, up to 5,000; 009 T12, plan A9): the given checklists no active
  schedule plans, as `{"checklistIds"}` in the order given.
- `unassigned` (009 T12): active schedules with nobody to do them, as `{"schedules": [{id,
  title}]}` by title, at most 500.

    uvicorn getaudits_schedules.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import FastAPI
from getaudits_shared.access_grant import GrantCapsule
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor, sql

from getaudits_schedules.access import occurrence_capsule_sql
from getaudits_schedules.status import derive, status_sql

_ID = re.compile(r"^[0-9a-f]{32}$")
MAX_DAYS = 366
MAX_IDS = 1000
GROUPS = {
    "none": (sql.SQL("NULL::text"), sql.SQL("NULL::text")),
    "location": (sql.SQL("o.location_id::text"), sql.SQL("max(o.location_name)")),
    "checklist": (sql.SQL("o.checklist_id::text"), sql.SQL("max(o.checklist_name)")),
}
BUCKETS = ("none", "day", "week", "month")


def _refuse(message: str) -> InternalRefusal:
    return InternalRefusal("invalid_request", message)


def _date(args: dict[str, Any], key: str) -> date:
    value = args.get(key)
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise _refuse(f"{key} must be a date (YYYY-MM-DD).")


def _ids(args: dict[str, Any], key: str) -> list[str] | None:
    value = args.get(key)
    if value is None:
        return None
    if (
        not isinstance(value, list)
        or len(value) > MAX_IDS
        or not all(isinstance(v, str) and _ID.match(v) for v in value)
    ):
        raise _refuse(f"{key} must be a list of up to {MAX_IDS} ids.")
    return value


SCOPE_KEYS = ("entity_ids", "location_ids", "checklist_ids", "department_ids", "checklist_tag_ids")
MAX_CAPSULES = 50


def _scope(args: dict[str, Any]) -> sql.Composable | None:
    """The caller's access scope (007 T10, FR-007-03): a list of capsules, each with the grant's
    dimension lists. Occurrences count when any capsule covers them; an empty list covers none.
    Absent means the caller applies no scope."""
    value = args.get("scope")
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > MAX_CAPSULES:
        raise _refuse(f"scope must be a list of up to {MAX_CAPSULES} capsules.")
    capsules = []
    for raw in value:
        if not isinstance(raw, dict) or set(raw) - set(SCOPE_KEYS):
            raise _refuse(f"each scope capsule may only have {', '.join(SCOPE_KEYS)}.")
        dims = {key: _ids(raw, key) or [] for key in SCOPE_KEYS}
        capsules.append(GrantCapsule(policy_id="0" * 32, grants={}, **dims))
    if not capsules:
        return sql.SQL("FALSE")
    return sql.SQL("({})").format(
        sql.SQL(" OR ").join(occurrence_capsule_sql(c, "o", "s") for c in capsules)
    )


def _int(args: dict[str, Any], key: str, default: int, top: int) -> int:
    value = args.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= top:
        raise _refuse(f"{key} must be 1 to {top}.")
    return value


def counts_op(clock: Callable[[], datetime]):
    async def occurrence_counts(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        start, end = _date(args, "from"), _date(args, "to")
        if end < start or (end - start).days > MAX_DAYS:
            raise _refuse(f"to must be on or after from and at most {MAX_DAYS} days later.")
        group_by, bucket = args.get("group_by", "none"), args.get("bucket", "none")
        if group_by not in GROUPS:
            raise _refuse("group_by must be location, checklist or none.")
        if bucket not in BUCKETS:
            raise _refuse("bucket must be day, week, month or none.")
        filters = [sql.SQL("NOT o.archived"), sql.SQL("o.slot_date BETWEEN %(from)s AND %(to)s")]
        params: dict[str, Any] = {"from": start, "to": end}
        for key, column in (("location_ids", "location_id"), ("checklist_ids", "checklist_id")):
            ids = _ids(args, key)
            if ids is not None:
                filters.append(
                    sql.SQL("o.{} = ANY(%({})s)").format(sql.Identifier(column), sql.SQL(key))
                )
                params[key] = ids
        scope = _scope(args)
        if scope is not None:
            filters.append(scope)
        group_id, group_name = GROUPS[group_by]
        bucket_sql = (
            sql.SQL("NULL::date")
            if bucket == "none"
            else sql.SQL("date_trunc({}, o.slot_date)::date").format(sql.Literal(bucket))
        )
        query = sql.SQL(
            "SELECT {gid} AS group_id, {gname} AS group_name, {bucket} AS bucket,"
            " count(*) AS planned,"
            " count(*) FILTER (WHERE o.status = 3 AND o.completed_at <= o.ends_at) AS on_time,"
            " count(*) FILTER (WHERE o.status = 3 AND o.completed_at > o.ends_at) AS late,"
            " count(*) FILTER (WHERE {status} = 'missed') AS missed,"
            " count(*) FILTER (WHERE o.status = 4) AS skipped"
            " FROM schedules.occurrences o JOIN schedules.schedules s"
            " ON s.tenant_id = o.tenant_id AND s.id = o.schedule_id"
            " WHERE {where} GROUP BY 1, 3 ORDER BY 1 NULLS FIRST, 3 NULLS FIRST"
        ).format(
            gid=group_id,
            gname=group_name,
            bucket=bucket_sql,
            status=status_sql(clock()),
            where=sql.SQL(" AND ").join(filters),
        )
        await cur.execute(query, params)
        return {
            "rows": [
                {
                    "groupId": r["group_id"],
                    "groupName": r["group_name"],
                    "bucket": r["bucket"].isoformat() if r["bucket"] else None,
                    "planned": r["planned"],
                    "completedOnTime": r["on_time"],
                    "completedLate": r["late"],
                    "missed": r["missed"],
                    "skipped": r["skipped"],
                }
                for r in await cur.fetchall()
            ]
        }

    return occurrence_counts


def upcoming_op(clock: Callable[[], datetime]):
    async def upcoming(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        user_id = args.get("user_id")
        if not isinstance(user_id, str) or not _ID.match(user_id):
            raise _refuse("user_id must be a 32 character id.")
        days = _int(args, "days", 7, 14)
        limit = _int(args, "limit", 10, 50)
        now = clock()
        await cur.execute(
            "SELECT o.id, o.schedule_id, o.location_id, o.location_name, o.checklist_id,"
            " o.checklist_name, o.time_zone, o.starts_at, o.ends_at, o.status,"
            " s.due_soon_minutes, s.late_minutes, count(*) OVER () AS total"
            " FROM schedules.occurrences o JOIN schedules.schedules s"
            " ON s.tenant_id = o.tenant_id AND s.id = o.schedule_id"
            " WHERE NOT o.archived AND o.status IN (1, 2) AND %s = ANY(o.assignee_ids)"
            " AND o.ends_at > %s AND o.starts_at < %s ORDER BY o.starts_at, o.id LIMIT %s",
            (user_id, now, now + timedelta(days=days), limit),
        )
        rows = await cur.fetchall()
        return {
            "total": rows[0]["total"] if rows else 0,
            "items": [
                {
                    "id": r["id"],
                    "scheduleId": r["schedule_id"],
                    "locationId": r["location_id"],
                    "locationName": r["location_name"],
                    "checklistId": r["checklist_id"],
                    "checklistName": r["checklist_name"],
                    "timeZone": r["time_zone"],
                    "startsAt": r["starts_at"].isoformat(),
                    "endsAt": r["ends_at"].isoformat(),
                    "status": derive(
                        r["status"],
                        r["starts_at"],
                        r["ends_at"],
                        due_soon_minutes=r["due_soon_minutes"],
                        late_minutes=r["late_minutes"],
                        now=now,
                    ),
                }
                for r in rows
            ],
        }

    return upcoming


MAX_HEALTH_IDS = 5000
MAX_UNASSIGNED = 500


async def unscheduled(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    value = args.get("checklist_ids")
    if (
        not isinstance(value, list)
        or len(value) > MAX_HEALTH_IDS
        or not all(isinstance(v, str) and _ID.match(v) for v in value)
    ):
        raise _refuse(f"checklist_ids must be a list of up to {MAX_HEALTH_IDS} ids.")
    await cur.execute(
        "SELECT DISTINCT k FROM schedules.schedules s, unnest(s.checklist_ids) AS k"
        " WHERE s.status = 1 AND k = ANY(%s::text[])",
        (value,),
    )
    planned = {r["k"] for r in await cur.fetchall()}
    return {"checklistIds": [k for k in value if k not in planned]}


async def unassigned(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    await cur.execute(
        "SELECT id, title FROM schedules.schedules WHERE status = 1 AND assignee_ids = '{}'"
        " ORDER BY lower(title), id LIMIT %s",
        (MAX_UNASSIGNED,),
    )
    return {"schedules": [{"id": r["id"], "title": r["title"]} for r in await cur.fetchall()]}


def create_schedules_internal_app(
    *, clock: Callable[[], datetime] | None = None, **kwargs: Any
) -> FastAPI:
    now = clock or (lambda: datetime.now(UTC))
    operations = {
        "occurrence_counts": counts_op(now),
        "upcoming": upcoming_op(now),
        "unscheduled": unscheduled,
        "unassigned": unassigned,
    }
    return create_internal_app("schedules", operations, **kwargs)


app = create_schedules_internal_app()
