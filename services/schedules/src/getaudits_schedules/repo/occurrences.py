"""SQL for occurrences (004 T7). Row-level security limits every row to the tenant.

Every value goes in as a literal (`sql.Literal`) and no parameters are passed, so search text
with `%` in it is never read as a placeholder. Queries join the schedule (`s`) for its title,
category, rule, lead times and resolved names.
"""

from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from getaudits_schedules.status import status_sql

FROM = sql.SQL(
    "schedules.occurrences o JOIN schedules.schedules s"
    " ON s.tenant_id = o.tenant_id AND s.id = o.schedule_id"
)
SORTS = {
    "date": "o.starts_at",
    "title": "lower(s.title)",
    "company": "lower(o.company_name)",
    "location": "lower(o.location_name)",
    "checklist": "lower(o.checklist_name)",
    "frequency": "s.rule ->> 'kind'",
    "status": "derived",
}


@dataclass(frozen=True)
class Filters:
    """FR-004-20. Status is kept apart: tab counts ignore it (FR-004-21)."""

    date_from: date
    date_to: date
    search: str | None = None
    title: str | None = None
    schedule_id: str | None = None
    company_id: str | None = None
    location_id: str | None = None
    department_id: str | None = None
    category: str | None = None
    frequency: str | None = None
    checklist_id: str | None = None
    assignee_id: str | None = None
    started_by: str | None = None
    started: bool | None = None
    created_by: str | None = None
    reason: str | None = None
    start_from: time | None = None
    start_to: time | None = None
    statuses: tuple[str, ...] = ()


def _like(text: str) -> sql.Composable:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return sql.Literal(f"%{escaped}%")


def conditions(f: Filters, visible: sql.Composable) -> list[sql.Composable]:
    local = sql.SQL("(o.starts_at AT TIME ZONE o.time_zone)")
    out: list[sql.Composable] = [
        visible,
        sql.SQL("NOT o.archived"),
        sql.SQL("{}::date BETWEEN {} AND {}").format(
            local, sql.Literal(f.date_from), sql.Literal(f.date_to)
        ),
    ]

    def eq(column: str, value: Any) -> None:
        if value is not None:
            out.append(sql.SQL(column + " = {}").format(sql.Literal(value)))

    if f.search:
        like = _like(f.search)
        out.append(
            sql.SQL(
                "(s.title ILIKE {l} OR o.location_name ILIKE {l} OR o.checklist_name ILIKE {l}"
                " OR EXISTS (SELECT 1 FROM jsonb_array_elements(s.resolved -> 'assignees') AS p(v)"
                " WHERE (v ->> 'id') = ANY(o.assignee_ids) AND (v ->> 'name') ILIKE {l}))"
            ).format(l=like)
        )
    if f.title:
        out.append(sql.SQL("s.title ILIKE {}").format(_like(f.title)))
    if f.reason:
        out.append(sql.SQL("o.skip_reason ILIKE {}").format(_like(f.reason)))
    eq("o.schedule_id", f.schedule_id)
    eq("o.company_id", f.company_id)
    eq("o.location_id", f.location_id)
    eq("o.checklist_id", f.checklist_id)
    eq("o.started_by", f.started_by)
    eq("s.created_by", f.created_by)
    eq("s.rule ->> 'kind'", f.frequency)
    if f.category:
        out.append(sql.SQL("lower(s.category) = lower({})").format(sql.Literal(f.category)))
    if f.department_id:
        out.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM jsonb_array_elements(s.resolved -> 'checklists') AS c(v)"
                " WHERE (v ->> 'id') = o.checklist_id::text AND (v -> 'departmentIds') ? {})"
            ).format(sql.Literal(f.department_id))
        )
    if f.assignee_id:
        out.append(sql.SQL("o.assignee_ids @> {}::text[]").format(sql.Literal([f.assignee_id])))
    if f.started is not None:
        out.append(sql.SQL("o.started_at IS NOT NULL" if f.started else "o.started_at IS NULL"))
    if f.start_from is not None:
        out.append(sql.SQL("{}::time >= {}").format(local, sql.Literal(f.start_from)))
    if f.start_to is not None:
        out.append(sql.SQL("{}::time <= {}").format(local, sql.Literal(f.start_to)))
    return out


def _where(parts: list[sql.Composable]) -> sql.Composable:
    return sql.SQL(" AND ").join(parts)


def _with_status(f: Filters, parts: list[sql.Composable], now: datetime) -> list[sql.Composable]:
    if not f.statuses:
        return parts
    return [
        *parts,
        sql.SQL("{} = ANY({}::text[])").format(status_sql(now), sql.Literal(list(f.statuses))),
    ]


async def counts(
    cur: AsyncCursor, f: Filters, visible: sql.Composable, now: datetime
) -> dict[str, int]:
    await cur.execute(
        sql.SQL("SELECT {} AS derived, count(*) AS n FROM {} WHERE {} GROUP BY 1").format(
            status_sql(now), FROM, _where(conditions(f, visible))
        )
    )
    return {row["derived"]: row["n"] for row in await cur.fetchall()}


SELECT = (
    "o.id, o.schedule_id, o.company_id, o.company_name, o.location_id, o.location_name,"
    " o.time_zone, o.checklist_id, o.checklist_name, o.assignee_ids, o.mode, o.starts_at,"
    " o.ends_at, o.locked, o.edited, o.audit_id, o.started_by, o.started_by_name, o.started_at,"
    " o.completed_at, o.skip_reason, o.skipped_by_name, o.skipped_at, s.title, s.category,"
    " s.rule, s.status AS schedule_status, s.resolved -> 'assignees' AS people,"
    " o.assignee_names, o.status AS stored_status, o.slot_date, o.assignee_key,"
    " s.resolved -> 'checklists' AS checklists"
)


async def page(
    cur: AsyncCursor,
    f: Filters,
    visible: sql.Composable,
    now: datetime,
    *,
    sort: str,
    descending: bool,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where = _where(_with_status(f, conditions(f, visible), now))
    await cur.execute(sql.SQL("SELECT count(*) AS n FROM {} WHERE {}").format(FROM, where))
    total = (await cur.fetchone())["n"]
    direction = sql.SQL("DESC" if descending else "ASC")
    await cur.execute(
        sql.SQL(
            "SELECT {cols}, {st} AS derived FROM {f} WHERE {w}"
            " ORDER BY {key} {d}, o.starts_at {d}, o.id LIMIT {lim} OFFSET {off}"
        ).format(
            cols=sql.SQL(SELECT),
            st=status_sql(now),
            f=FROM,
            w=where,
            key=sql.SQL(SORTS[sort]),
            d=direction,
            lim=sql.Literal(limit),
            off=sql.Literal(offset),
        )
    )
    return list(await cur.fetchall()), total


async def calendar(
    cur: AsyncCursor, f: Filters, visible: sql.Composable, now: datetime, limit: int
) -> list[dict[str, Any]]:
    await cur.execute(
        sql.SQL(
            "SELECT o.id, o.schedule_id, s.title, o.location_name, o.checklist_name, o.time_zone,"
            " o.starts_at, o.ends_at, {st} AS derived FROM {f} WHERE {w}"
            " ORDER BY o.starts_at, o.id LIMIT {lim}"
        ).format(
            st=status_sql(now),
            f=FROM,
            w=_where(_with_status(f, conditions(f, visible), now)),
            lim=sql.Literal(limit),
        )
    )
    return list(await cur.fetchall())


GROUPS = {
    "location": ("o.location_id::text", "o.location_name", sql.SQL("")),
    "checklist": ("o.checklist_id::text", "o.checklist_name", sql.SQL("")),
    "assignee": (
        "a.id",
        # The occurrence's own names first: reassigning may add people the schedule lacks.
        "coalesce(o.assignee_names ->> a.id, p.name, '')",
        sql.SQL(
            " CROSS JOIN LATERAL unnest(o.assignee_ids) AS a(id)"
            " LEFT JOIN LATERAL (SELECT v ->> 'name' AS name"
            " FROM jsonb_array_elements(s.resolved -> 'assignees') AS r(v)"
            " WHERE (v ->> 'id') = a.id LIMIT 1) AS p ON TRUE"
        ),
    ),
}


async def summary(
    cur: AsyncCursor, f: Filters, visible: sql.Composable, now: datetime, group_by: str
) -> list[dict[str, Any]]:
    key, name, joins = GROUPS[group_by]
    await cur.execute(
        sql.SQL(
            "SELECT {k} AS id, {n} AS name, {st} AS derived, count(*) AS n FROM {f}{j}"
            " WHERE {w} GROUP BY 1, 2, 3 ORDER BY lower({n}), 1"
        ).format(
            k=sql.SQL(key),
            n=sql.SQL(name),
            st=status_sql(now),
            f=FROM,
            j=joins,
            w=_where(_with_status(f, conditions(f, visible), now)),
        )
    )
    return list(await cur.fetchall())


OPTION_LIMIT = 500
_VISIBLE_FROM = sql.SQL("FROM {} WHERE NOT o.archived AND {}")


async def filter_options(cur: AsyncCursor, visible: sql.Composable) -> dict[str, Any]:
    """Distinct names for the list filters (FR-004-20), from occurrences the caller can see."""
    base = _VISIBLE_FROM.format(FROM, visible)
    lim = sql.Literal(OPTION_LIMIT)

    async def pairs(id_sql: str, name_sql: str, extra: str = "") -> list[dict[str, str]]:
        await cur.execute(
            sql.SQL(
                "SELECT DISTINCT {i} AS id, {n} AS name {b}{e} AND {i} IS NOT NULL"
                " ORDER BY 2, 1 LIMIT {lim}"
            ).format(i=sql.SQL(id_sql), n=sql.SQL(name_sql), b=base, e=sql.SQL(extra), lim=lim)
        )
        return [{"id": r["id"], "name": r["name"] or ""} for r in await cur.fetchall()]

    out: dict[str, Any] = {
        "companies": await pairs("o.company_id::text", "o.company_name"),
        "locations": await pairs("o.location_id::text", "o.location_name"),
        "checklists": await pairs("o.checklist_id::text", "o.checklist_name"),
        "created_by": await pairs("s.created_by::text", "s.created_by_name"),
        "started_by": await pairs("o.started_by::text", "o.started_by_name"),
    }
    # Names given on the occurrence itself win over the schedule's resolved names.
    await cur.execute(
        sql.SQL(
            "SELECT DISTINCT a.id, coalesce(o.assignee_names ->> a.id, r.name, '') AS name"
            " FROM {f} CROSS JOIN LATERAL unnest(o.assignee_ids) AS a(id)"
            " LEFT JOIN LATERAL (SELECT v ->> 'name' AS name"
            " FROM jsonb_array_elements(s.resolved -> 'assignees') AS x(v)"
            " WHERE (v ->> 'id') = a.id LIMIT 1) AS r ON TRUE"
            " WHERE NOT o.archived AND {v} ORDER BY 2, 1 LIMIT {lim}"
        ).format(f=FROM, v=visible, lim=lim)
    )
    out["assignees"] = [{"id": r["id"], "name": r["name"]} for r in await cur.fetchall()]
    await cur.execute(
        sql.SQL(
            "SELECT DISTINCT s.category AS v {b} AND s.category <> '' ORDER BY 1 LIMIT {lim}"
        ).format(b=base, lim=lim)
    )
    out["categories"] = [r["v"] for r in await cur.fetchall()]
    # Department ids only: the remote names them from the platform lookups.
    await cur.execute(
        sql.SQL(
            "SELECT DISTINCT d.v FROM {f}"
            " CROSS JOIN LATERAL jsonb_array_elements(s.resolved -> 'checklists') AS c(x)"
            " CROSS JOIN LATERAL jsonb_array_elements_text(x -> 'departmentIds') AS d(v)"
            " WHERE (x ->> 'id') = o.checklist_id::text AND NOT o.archived AND {v}"
            " ORDER BY 1 LIMIT {lim}"
        ).format(f=FROM, v=visible, lim=lim)
    )
    out["department_ids"] = [r["v"] for r in await cur.fetchall()]
    return out


async def get(
    cur: AsyncCursor,
    occurrence_id: str,
    visible: sql.Composable,
    now: datetime,
    *,
    lock: bool = False,
) -> dict[str, Any] | None:
    await cur.execute(
        sql.SQL("SELECT {cols}, {st} AS derived FROM {f} WHERE o.id = {id} AND {v}{lock}").format(
            cols=sql.SQL(SELECT),
            st=status_sql(now),
            f=FROM,
            id=sql.Literal(occurrence_id),
            v=visible,
            lock=sql.SQL(" FOR UPDATE OF o" if lock else ""),
        )
    )
    return await cur.fetchone()


class SlotTakenError(Exception):
    """Another occurrence of the schedule already holds that location, checklist, person and day."""


async def update(cur: AsyncCursor, occurrence_id: str, fields: dict[str, Any]) -> None:
    """Change one occurrence. Raises SlotTakenError when the change would duplicate a slot."""
    values = {k: Jsonb(v) if k == "assignee_names" else v for k, v in fields.items()}
    statement = sql.SQL(
        "UPDATE schedules.occurrences SET {}, updated_at = now() WHERE id = {}"
    ).format(
        sql.SQL(", ").join(
            sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in values
        ),
        sql.Placeholder("occurrence_id"),
    )
    try:
        async with cur.connection.transaction():
            await cur.execute(statement, {**values, "occurrence_id": occurrence_id})
    except UniqueViolation as exc:
        raise SlotTakenError from exc


async def drop_following(cur: AsyncCursor, schedule_id: str, slot_date: date) -> None:
    """Plan A10: to-do, unedited occurrences from that day on leave the old schedule."""
    await cur.execute(
        "DELETE FROM schedules.occurrences WHERE schedule_id = %s AND slot_date >= %s"
        " AND status = 1 AND NOT edited",
        (schedule_id, slot_date),
    )


async def activity_page(
    cur: AsyncCursor, occurrence_id: str, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    await cur.execute(
        "SELECT count(*) AS n FROM schedules.activity_log WHERE entity_type = 'occurrence'"
        " AND entity_id = %s",
        (occurrence_id,),
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        "SELECT id, at, action, user_id, user_name, before, after FROM schedules.activity_log"
        " WHERE entity_type = 'occurrence' AND entity_id = %s"
        " ORDER BY at DESC, id DESC LIMIT %s OFFSET %s",
        (occurrence_id, limit, offset),
    )
    return list(await cur.fetchall()), total


async def exists(cur: AsyncCursor, occurrence_id: str) -> bool:
    await cur.execute("SELECT 1 FROM schedules.occurrences WHERE id = %s", (occurrence_id,))
    return await cur.fetchone() is not None
