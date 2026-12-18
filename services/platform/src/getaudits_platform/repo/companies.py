"""SQL for companies. Runs inside the request transaction; RLS limits rows to the tenant."""

from typing import Any

from psycopg import AsyncCursor, sql

COLUMNS = "id, name, code, description, status, created_at, updated_at"


def like_pattern(value: str) -> str:
    """ILIKE pattern for 'contains', with the wildcards in the value taken literally."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def get(cur: AsyncCursor, company_id: str, *, for_update: bool = False) -> dict | None:
    lock = " FOR UPDATE" if for_update else ""
    await cur.execute(
        f"SELECT {COLUMNS} FROM platform.companies WHERE id = %s{lock}",  # noqa: S608  (fixed text)
        (company_id,),
    )
    return await cur.fetchone()


async def page(
    cur: AsyncCursor,
    scope: sql.Composable,
    *,
    status: int,
    search: str | None,
    name: str | None,
    code: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = [sql.SQL("c.status = {}").format(sql.Literal(status)), scope]
    if search:
        where.append(
            sql.SQL("(c.name ILIKE {s} OR c.code ILIKE {s})").format(
                s=sql.Literal(like_pattern(search))
            )
        )
    if name:
        where.append(sql.SQL("c.name ILIKE {}").format(sql.Literal(like_pattern(name))))
    if code:
        where.append(sql.SQL("c.code ILIKE {}").format(sql.Literal(like_pattern(code))))
    clause = sql.SQL(" AND ").join(where)
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM platform.companies c WHERE {}").format(clause)
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        sql.SQL(
            "SELECT {cols} FROM platform.companies c WHERE {where}"
            " ORDER BY c.name, c.id LIMIT {limit} OFFSET {offset}"
        ).format(
            cols=sql.SQL(", ").join(sql.Identifier("c", col) for col in COLUMNS.split(", ")),
            where=clause,
            limit=sql.Literal(limit),
            offset=sql.Literal(offset),
        )
    )
    return list(await cur.fetchall()), total


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> dict:
    await cur.execute(
        f"INSERT INTO platform.companies (id, tenant_id, name, code, description)"  # noqa: S608
        f" VALUES (%(id)s, %(tenant_id)s, %(name)s, %(code)s, %(description)s)"
        f" RETURNING {COLUMNS}",
        row,
    )
    return await cur.fetchone()


async def update(cur: AsyncCursor, company_id: str, fields: dict[str, Any]) -> dict:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.companies SET {sets}, updated_at = now() WHERE id = %(id)s"
            " RETURNING {cols}"
        ).format(sets=sets, cols=sql.SQL(COLUMNS)),
        {**fields, "id": company_id},
    )
    return await cur.fetchone()
