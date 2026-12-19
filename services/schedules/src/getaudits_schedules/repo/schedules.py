"""SQL for schedules (004 T6). Row-level security limits every row to the tenant."""

from datetime import datetime
from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

ACTIVE, ARCHIVED = 1, 2
TO_DO = 1
COLUMNS = (
    "id, company_id, company_name, title, title_edited, category, description, location_picks,"
    " checklist_picks, assignee_picks, assignee_mode, responsible_only, rule, start_time,"
    " duration_minutes, due_soon_minutes, remind_before_start_minutes,"
    " remind_before_end_minutes, lock_default, late_minutes, resolved, location_ids,"
    " checklist_ids, assignee_ids, horizon_until, status, created_by, created_by_name,"
    " created_at, updated_at"
)
JSON_FIELDS = ("location_picks", "checklist_picks", "assignee_picks", "rule", "resolved")


def _values(row: dict[str, Any]) -> dict[str, Any]:
    return {k: Jsonb(v) if k in JSON_FIELDS else v for k, v in row.items()}


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> None:
    values = _values(row)
    names = list(values)
    await cur.execute(
        sql.SQL("INSERT INTO schedules.schedules ({}) VALUES ({})").format(
            sql.SQL(", ").join(sql.Identifier(n) for n in names),
            sql.SQL(", ").join(sql.Placeholder(n) for n in names),
        ),
        values,
    )


async def update(cur: AsyncCursor, schedule_id: str, fields: dict[str, Any]) -> None:
    values = _values(fields)
    await cur.execute(
        sql.SQL("UPDATE schedules.schedules SET {}, updated_at = now() WHERE id = {}").format(
            sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in values
            ),
            sql.Placeholder("schedule_id"),
        ),
        {**values, "schedule_id": schedule_id},
    )


async def get(
    cur: AsyncCursor, schedule_id: str, visible: sql.Composable, *, lock: bool = False
) -> dict[str, Any] | None:
    await cur.execute(
        sql.SQL("SELECT {} FROM schedules.schedules s WHERE s.id = %s AND {}{}").format(
            sql.SQL(COLUMNS), visible, sql.SQL(" FOR UPDATE" if lock else "")
        ),
        (schedule_id,),
    )
    return await cur.fetchone()


async def exists(cur: AsyncCursor, schedule_id: str) -> bool:
    await cur.execute("SELECT 1 FROM schedules.schedules WHERE id = %s", (schedule_id,))
    return await cur.fetchone() is not None


async def page(
    cur: AsyncCursor,
    *,
    visible: sql.Composable,
    status: int,
    search: str | None,
    company_id: str | None,
    category: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = [visible, sql.SQL("s.status = {}").format(sql.Literal(status))]
    if search:
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append(sql.SQL("s.title ILIKE {}").format(sql.Literal(pattern)))
    if company_id:
        where.append(sql.SQL("s.company_id = {}").format(sql.Literal(company_id)))
    if category:
        where.append(sql.SQL("lower(s.category) = lower({})").format(sql.Literal(category)))
    condition = sql.SQL(" AND ").join(where)
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM schedules.schedules s WHERE {}").format(condition)
    )
    total = (await cur.fetchone())["n"]
    # Every value is a literal here and no parameters are passed, so a `%` in a search pattern is
    # never read as a placeholder.
    await cur.execute(
        sql.SQL(
            "SELECT {} FROM schedules.schedules s WHERE {} ORDER BY lower(s.title), s.id"
            " LIMIT {} OFFSET {}"
        ).format(sql.SQL(COLUMNS), condition, sql.Literal(limit), sql.Literal(offset))
    )
    return list(await cur.fetchall()), total


async def upcoming_counts(
    cur: AsyncCursor, schedule_ids: list[str], now: datetime
) -> dict[str, int]:
    if not schedule_ids:
        return {}
    await cur.execute(
        "SELECT schedule_id, count(*) AS n FROM schedules.occurrences"
        " WHERE schedule_id::text = ANY(%s) AND status = %s AND NOT archived AND starts_at > %s"
        " GROUP BY schedule_id",
        (schedule_ids, TO_DO, now),
    )
    return {row["schedule_id"]: row["n"] for row in await cur.fetchall()}


async def drop_replaceable(cur: AsyncCursor, schedule_id: str, now: datetime) -> None:
    """Plan A9: future to-do occurrences never edited on their own are made again."""
    await cur.execute(
        "DELETE FROM schedules.occurrences WHERE schedule_id = %s AND status = %s"
        " AND NOT edited AND starts_at > %s",
        (schedule_id, TO_DO, now),
    )


async def set_future_archived(
    cur: AsyncCursor, schedule_id: str, now: datetime, archived: bool
) -> None:
    """FR-004-10: archiving hides future to-dos (kept for history); restoring shows them."""
    await cur.execute(
        "UPDATE schedules.occurrences SET archived = %s, updated_at = now()"
        " WHERE schedule_id = %s AND status = %s AND starts_at > %s AND archived <> %s",
        (archived, schedule_id, TO_DO, now, archived),
    )


async def activity_page(
    cur: AsyncCursor, entity_type: str, entity_id: str, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    await cur.execute(
        "SELECT count(*) AS n FROM schedules.activity_log WHERE entity_type = %s"
        " AND entity_id = %s",
        (entity_type, entity_id),
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        "SELECT id, at, action, user_id, user_name, before, after FROM schedules.activity_log"
        " WHERE entity_type = %s AND entity_id = %s ORDER BY at DESC, id DESC LIMIT %s OFFSET %s",
        (entity_type, entity_id, limit, offset),
    )
    return list(await cur.fetchall()), total
