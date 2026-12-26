"""SQL for locations and hierarchy nodes. Runs inside the request transaction (RLS on)."""

from typing import Any

from psycopg import AsyncCursor, sql

from getaudits_platform.repo.companies import like_pattern

COLUMNS = (
    "id",
    "company_id",
    "name",
    "code",
    "tags",
    "street",
    "city",
    "state",
    "postcode",
    "country",
    "latitude",
    "longitude",
    "time_zone",
    "hierarchy_node_id",
    "status",
    "created_at",
    "updated_at",
)
WRITABLE = (
    "company_id",
    "name",
    "code",
    "tags",
    "street",
    "city",
    "state",
    "postcode",
    "country",
    "latitude",
    "longitude",
    "time_zone",
    "hierarchy_node_id",
)


def _cols(alias: str | None = None) -> sql.Composable:
    return sql.SQL(", ").join(
        sql.Identifier(alias, c) if alias else sql.Identifier(c) for c in COLUMNS
    )


async def get(cur: AsyncCursor, location_id: str, *, for_update: bool = False) -> dict | None:
    query = sql.SQL("SELECT {} FROM platform.locations WHERE id = %s").format(_cols())
    if for_update:
        query = query + sql.SQL(" FOR UPDATE")
    await cur.execute(query, (location_id,))
    return await cur.fetchone()


async def get_many(cur: AsyncCursor, ids: list[str], *, for_update: bool = False) -> list[dict]:
    """Rows by id. Locks are taken in id order, so two changes never wait for each other."""
    query = sql.SQL(
        "SELECT {} FROM platform.locations WHERE id::text = ANY(%s) ORDER BY id"
    ).format(_cols())
    if for_update:
        query = query + sql.SQL(" FOR UPDATE")
    await cur.execute(query, (ids,))
    return list(await cur.fetchall())


async def page(
    cur: AsyncCursor,
    scope: sql.Composable,
    *,
    status: int,
    company_id: str | None,
    search: str | None,
    name: str | None,
    code: str | None,
    tags: list[str] | None,
    address: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = [sql.SQL("l.status = {}").format(sql.Literal(status)), scope]
    if company_id:
        where.append(sql.SQL("l.company_id = {}").format(sql.Literal(company_id)))
    if search:
        where.append(
            sql.SQL("(l.name ILIKE {s} OR l.code ILIKE {s})").format(
                s=sql.Literal(like_pattern(search))
            )
        )
    if name:
        where.append(sql.SQL("l.name ILIKE {}").format(sql.Literal(like_pattern(name))))
    if code:
        where.append(sql.SQL("l.code ILIKE {}").format(sql.Literal(like_pattern(code))))
    if tags:
        where.append(sql.SQL("l.tags && {}::text[]").format(sql.Literal(tags)))
    if address:
        where.append(
            sql.SQL(
                "concat_ws(' ', l.street, l.city, l.state, l.postcode, l.country) ILIKE {}"
            ).format(sql.Literal(like_pattern(address)))
        )
    clause = sql.SQL(" AND ").join(where)
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM platform.locations l WHERE {}").format(clause)
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        sql.SQL(
            "SELECT {cols} FROM platform.locations l WHERE {where}"
            " ORDER BY l.name, l.id LIMIT {limit} OFFSET {offset}"
        ).format(
            cols=_cols("l"), where=clause, limit=sql.Literal(limit), offset=sql.Literal(offset)
        )
    )
    return list(await cur.fetchall()), total


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> dict:
    keys = ["id", "tenant_id", *WRITABLE]
    await cur.execute(
        sql.SQL("INSERT INTO platform.locations ({}) VALUES ({}) RETURNING {}").format(
            sql.SQL(", ").join(map(sql.Identifier, keys)),
            sql.SQL(", ").join(sql.Placeholder(k) for k in keys),
            _cols(),
        ),
        row,
    )
    return await cur.fetchone()


async def update(cur: AsyncCursor, location_id: str, fields: dict[str, Any]) -> dict:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.locations SET {}, updated_at = now() WHERE id = {} RETURNING {}"
        ).format(sets, sql.Placeholder("__id"), _cols()),
        {**fields, "__id": location_id},
    )
    return await cur.fetchone()


async def company_status(cur: AsyncCursor, company_id: str) -> int | None:
    await cur.execute("SELECT status FROM platform.companies WHERE id = %s", (company_id,))
    row = await cur.fetchone()
    return row["status"] if row else None


async def node_exists(cur: AsyncCursor, node_id: str) -> bool:
    await cur.execute("SELECT 1 FROM platform.hierarchy_nodes WHERE id = %s", (node_id,))
    return await cur.fetchone() is not None


async def hierarchy_nodes(cur: AsyncCursor, hierarchy_type: str | None) -> list[dict[str, Any]]:
    query = (
        "SELECT n.id, n.hierarchy_type_id, t.type AS hierarchy_type, n.parent_id, n.name,"
        " n.code, n.path, n.tags, n.status FROM platform.hierarchy_nodes n"
        " JOIN platform.hierarchy_types t ON t.id = n.hierarchy_type_id"
        " WHERE n.status = 1 AND (%(type)s::text IS NULL OR t.type = %(type)s::text)"
        " ORDER BY n.path, n.name"
    )
    await cur.execute(query, {"type": hierarchy_type})
    return list(await cur.fetchall())
