"""SQL for changes to many records (feature 032). Runs inside the request transaction (RLS on)."""

from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

_CHANGE = """
SELECT b.id, b.kind, b.change, b.created_by, b.created_at, b.applied_at, b.undone_at,
       coalesce(c.name, 'Someone') AS created_by_name, z.name AS undone_by_name,
       coalesce((SELECT jsonb_object_agg(s.state, s.n) FROM (
         SELECT i.state, count(*) AS n FROM platform.bulk_change_items i
         WHERE i.tenant_id = b.tenant_id AND i.change_id = b.id GROUP BY i.state) s),
         '{}') AS counts,
       b.created_at < now() - interval '1 hour' AS check_expired,
       b.applied_at < now() - interval '24 hours' AS undo_expired
FROM platform.bulk_changes b
LEFT JOIN platform.users c ON c.tenant_id = b.tenant_id AND c.id = b.created_by
LEFT JOIN platform.users z ON z.tenant_id = b.tenant_id AND z.id = b.undone_by
"""


async def insert(cur: AsyncCursor, row: dict[str, Any], items: list[dict[str, Any]]) -> None:
    await cur.execute(
        "INSERT INTO platform.bulk_changes (id, tenant_id, kind, change, created_by)"
        " VALUES (%s, %s, %s, %s, %s)",
        (row["id"], row["tenant_id"], row["kind"], Jsonb(row["change"]), row["created_by"]),
    )
    await cur.executemany(
        "INSERT INTO platform.bulk_change_items"
        " (tenant_id, change_id, entity_id, name, before, after, state, reason)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        [
            (
                row["tenant_id"],
                row["id"],
                i["entity_id"],
                i["name"],
                Jsonb(i["before"]),
                Jsonb(i["after"]),
                i["state"],
                i["reason"],
            )
            for i in items
        ],
    )


async def lock(cur: AsyncCursor, change_id: str) -> None:
    await cur.execute("SELECT 1 FROM platform.bulk_changes WHERE id = %s FOR UPDATE", (change_id,))


async def get(cur: AsyncCursor, change_id: str) -> dict[str, Any] | None:
    await cur.execute(_CHANGE + " WHERE b.id = %s", (change_id,))
    return await cur.fetchone()


async def page(
    cur: AsyncCursor, created_by: str | None, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    """Applied changes, newest first; everyone's when `created_by` is empty."""
    where = "b.applied_at IS NOT NULL AND (%(by)s::text IS NULL OR b.created_by = %(by)s)"
    params = {"by": created_by, "limit": limit, "offset": offset}
    await cur.execute(
        f"SELECT count(*) AS n FROM platform.bulk_changes b WHERE {where}",  # noqa: S608  (fixed text)
        params,
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        _CHANGE + f" WHERE {where} ORDER BY b.applied_at DESC, b.id"
        " LIMIT %(limit)s OFFSET %(offset)s",
        params,
    )
    return list(await cur.fetchall()), total


async def items(
    cur: AsyncCursor,
    change_id: str,
    states: list[str] | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    where = "change_id = %(id)s AND (%(states)s::text[] IS NULL OR state = ANY(%(states)s::text[]))"
    params = {"id": change_id, "states": states, "limit": limit, "offset": offset}
    await cur.execute(
        f"SELECT count(*) AS n FROM platform.bulk_change_items WHERE {where}",  # noqa: S608  (fixed text)
        params,
    )
    total = (await cur.fetchone())["n"]
    # What cannot change comes first: it is what somebody may want to act on.
    await cur.execute(
        "SELECT entity_id, name, before, after, state, reason FROM platform.bulk_change_items"  # noqa: S608  (fixed text)
        f" WHERE {where} ORDER BY reason IS NULL, state = 'same', name, entity_id"
        " LIMIT %(limit)s OFFSET %(offset)s",
        params,
    )
    return list(await cur.fetchall()), total


async def set_states(
    cur: AsyncCursor, change_id: str, results: list[tuple[str, str, str | None]]
) -> None:
    await cur.executemany(
        "UPDATE platform.bulk_change_items SET state = %s, reason = %s"
        " WHERE change_id = %s AND entity_id = %s",
        [(state, reason, change_id, entity) for entity, state, reason in results],
    )


async def write(cur: AsyncCursor, kind: str, entity_id: str, fields: dict[str, Any]) -> None:
    """Fields of one record. Reads nothing back, so many can be sent to the database together."""
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL("UPDATE platform.{} SET {}, updated_at = now() WHERE id = %(__id)s").format(
            sql.Identifier({"location": "locations", "user": "users"}[kind]), sets
        ),
        {**fields, "__id": entity_id},
    )


async def mark_applied(cur: AsyncCursor, change_id: str) -> None:
    await cur.execute(
        "UPDATE platform.bulk_changes SET applied_at = now() WHERE id = %s", (change_id,)
    )


async def mark_undone(cur: AsyncCursor, change_id: str, user_id: str) -> None:
    await cur.execute(
        "UPDATE platform.bulk_changes SET undone_at = now(), undone_by = %s WHERE id = %s",
        (user_id, change_id),
    )


async def names(cur: AsyncCursor, table: str, ids: list[str]) -> dict[str, str]:
    """Names of records other fields point at. `table` is one of the four fixed below."""
    if table not in ("roles", "users", "locations", "hierarchy_nodes"):
        raise ValueError(table)
    if not ids:
        return {}
    await cur.execute(
        f"SELECT id, name FROM platform.{table} WHERE id::text = ANY(%s)",  # noqa: S608  (checked above)
        (ids,),
    )
    return {r["id"]: r["name"] for r in await cur.fetchall()}


async def managers(cur: AsyncCursor) -> dict[str, str | None]:
    await cur.execute("SELECT id, reports_to_user_id FROM platform.users")
    return {r["id"]: r["reports_to_user_id"] for r in await cur.fetchall()}
