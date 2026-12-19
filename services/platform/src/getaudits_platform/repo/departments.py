"""SQL for departments. Runs inside the request transaction; RLS limits rows to the tenant."""

from typing import Any

from getaudits_shared.errors import ApiError
from psycopg import AsyncCursor, sql

from getaudits_platform.repo.companies import like_pattern

COLUMNS = "id, name, icon, tags, status, created_at, updated_at"


async def get(cur: AsyncCursor, dept_id: str, *, lock: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if lock else ""
    await cur.execute(
        f"SELECT {COLUMNS} FROM platform.departments WHERE id = %s{suffix}",  # noqa: S608
        (dept_id,),
    )
    return await cur.fetchone()


async def page(
    cur: AsyncCursor,
    *,
    status: int,
    search: str | None,
    tag: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = [sql.SQL("status = {}").format(sql.Literal(status))]
    if search:
        where.append(sql.SQL("name ILIKE {}").format(sql.Literal(like_pattern(search))))
    if tag:
        where.append(sql.SQL("{} = ANY(tags)").format(sql.Literal(tag)))
    clause = sql.SQL(" AND ").join(where)
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM platform.departments WHERE {}").format(clause)
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        sql.SQL(
            "SELECT {cols} FROM platform.departments WHERE {where}"
            " ORDER BY name, id LIMIT {limit} OFFSET {offset}"
        ).format(
            cols=sql.SQL(COLUMNS),
            where=clause,
            limit=sql.Literal(limit),
            offset=sql.Literal(offset),
        )
    )
    return list(await cur.fetchall()), total


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> dict:
    await cur.execute(
        "INSERT INTO platform.departments (id, tenant_id, name, icon, tags)"  # noqa: S608
        " VALUES (%(id)s, %(tenant_id)s, %(name)s, %(icon)s, %(tags)s)"
        f" RETURNING {COLUMNS}",
        row,
    )
    return await cur.fetchone()


async def update(cur: AsyncCursor, dept_id: str, fields: dict[str, Any]) -> dict:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.departments SET {sets}, updated_at = now() WHERE id = %(id)s"
            " RETURNING {cols}"
        ).format(sets=sets, cols=sql.SQL(COLUMNS)),
        {**fields, "id": dept_id},
    )
    return await cur.fetchone()


async def check_ids(cur: AsyncCursor, ids: list[str], keep: list[str] | None = None) -> None:
    """Departments newly chosen in a selection must exist and be active (FR-002-32). Ones the
    selection already held stay, so archiving a department does not break saved sets."""
    new = sorted(set(ids) - set(keep or []))
    if not new:
        return
    await cur.execute(
        "SELECT id FROM platform.departments WHERE id = ANY(%s) AND status = 1", (new,)
    )
    found = {r["id"] for r in await cur.fetchall()}
    missing = [i for i in new if i not in found]
    if missing:
        raise ApiError(
            422,
            "invalid_department",
            "Choose active departments",
            {"departmentIds": missing},
        )
