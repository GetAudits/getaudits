"""SQL for hierarchy types and nodes. Runs inside the request transaction; RLS limits rows.

A node's path is its parent's path followed by its own id and '/'; the root's path is '/'.
Ids never change, so a rename leaves paths alone and a move rewrites one prefix.
"""

import re
from typing import Any

from psycopg import AsyncCursor, sql

TYPE_COLUMNS = "id, type, name, is_analytics_spine, status"
NODE_SELECT = """
SELECT n.id, n.hierarchy_type_id, t.type AS hierarchy_type, t.name AS hierarchy_type_name,
       n.parent_id, n.name, n.code, n.path, n.tags, n.status, n.created_at, n.updated_at,
       (SELECT count(*) FROM platform.hierarchy_nodes c
         WHERE c.parent_id = n.id AND c.status = 1) AS child_count,
       (SELECT count(*) FROM platform.locations l
         WHERE l.hierarchy_node_id = n.id AND l.status = 1) AS location_count
FROM platform.hierarchy_nodes n
JOIN platform.hierarchy_types t ON t.id = n.hierarchy_type_id
"""


def type_key(name: str) -> str:
    """A stable key from a type name: upper case letters, digits and underscores."""
    key = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")
    return key[:40] or "TYPE"


async def types(cur: AsyncCursor) -> list[dict[str, Any]]:
    await cur.execute(
        f"SELECT {TYPE_COLUMNS} FROM platform.hierarchy_types"  # noqa: S608 (fixed text)
        " ORDER BY is_analytics_spine DESC, name, id"
    )
    return list(await cur.fetchall())


async def get_type(cur: AsyncCursor, type_id: str, *, lock: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if lock else ""
    await cur.execute(
        f"SELECT {TYPE_COLUMNS} FROM platform.hierarchy_types WHERE id = %s{suffix}",  # noqa: S608 (fixed text)
        (type_id,),
    )
    return await cur.fetchone()


async def name_taken(cur: AsyncCursor, name: str, except_id: str | None = None) -> bool:
    await cur.execute(
        "SELECT 1 FROM platform.hierarchy_types WHERE lower(name) = lower(%s)"
        " AND (%s::text IS NULL OR id <> %s::text)",
        (name, except_id, except_id),
    )
    return await cur.fetchone() is not None


async def insert_type(cur: AsyncCursor, row: dict[str, Any]) -> dict:
    await cur.execute(
        "INSERT INTO platform.hierarchy_types (id, tenant_id, type, name, is_analytics_spine)"  # noqa: S608 (fixed text)
        " VALUES (%(id)s, %(tenant_id)s, %(type)s, %(name)s, %(is_analytics_spine)s)"
        f" RETURNING {TYPE_COLUMNS}",
        row,
    )
    return await cur.fetchone()


async def update_type(cur: AsyncCursor, type_id: str, name: str, spine: bool) -> dict:
    await cur.execute(
        "UPDATE platform.hierarchy_types SET name = %s, is_analytics_spine = %s,"  # noqa: S608 (fixed text)
        f" updated_at = now() WHERE id = %s RETURNING {TYPE_COLUMNS}",
        (name, spine, type_id),
    )
    return await cur.fetchone()


async def clear_spine(cur: AsyncCursor, except_id: str) -> None:
    """Only one type is the analytics spine (A14)."""
    await cur.execute(
        "UPDATE platform.hierarchy_types SET is_analytics_spine = false, updated_at = now()"
        " WHERE is_analytics_spine AND id <> %s",
        (except_id,),
    )


async def nodes(cur: AsyncCursor, status: int) -> list[dict[str, Any]]:
    await cur.execute(NODE_SELECT + " WHERE n.status = %s ORDER BY n.path, n.name", (status,))
    return list(await cur.fetchall())


async def get_node(cur: AsyncCursor, node_id: str, *, lock: bool = False) -> dict | None:
    if lock:
        await cur.execute(
            "SELECT id FROM platform.hierarchy_nodes WHERE id = %s FOR UPDATE", (node_id,)
        )
        if await cur.fetchone() is None:
            return None
    await cur.execute(NODE_SELECT + " WHERE n.id = %s", (node_id,))
    return await cur.fetchone()


async def insert_node(cur: AsyncCursor, row: dict[str, Any]) -> None:
    await cur.execute(
        "INSERT INTO platform.hierarchy_nodes"
        " (id, tenant_id, hierarchy_type_id, parent_id, name, code, path, tags)"
        " VALUES (%(id)s, %(tenant_id)s, %(hierarchy_type_id)s, %(parent_id)s, %(name)s,"
        " %(code)s, %(path)s, %(tags)s)",
        row,
    )


async def update_node(cur: AsyncCursor, node_id: str, fields: dict[str, Any]) -> None:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.hierarchy_nodes SET {sets}, updated_at = now() WHERE id = %(id)s"
        ).format(sets=sets),
        {**fields, "id": node_id},
    )


async def move_subtree(cur: AsyncCursor, node_id: str, parent_id: str, old: str, new: str) -> None:
    """Re-parent one node and rewrite every path under it, in the caller's transaction."""
    await cur.execute(
        "UPDATE platform.hierarchy_nodes SET parent_id = %s, updated_at = now() WHERE id = %s",
        (parent_id, node_id),
    )
    await cur.execute(
        "UPDATE platform.hierarchy_nodes SET path = %s || substr(path, length(%s) + 1)"
        " WHERE left(path, length(%s)) = %s",
        (new, old, old, old),
    )
