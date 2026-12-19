"""SQL for custom fields. Runs inside the request transaction; RLS limits rows to the tenant."""

import json
from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_platform.repo.companies import like_pattern

COLUMNS = (
    "id, field_name, display_name, field_type, options, default_value, mandatory, show_in_app,"
    " status, created_at, updated_at"
)


def stored_default(field_type: str, value: str | list[str] | None) -> str | None:
    """Multiple choice defaults are kept as a JSON array in the text column."""
    if value is None:
        return None
    return json.dumps(value) if field_type == "multi_choice" else str(value)


def shown_default(field_type: str, value: str | None) -> str | list[str] | None:
    if value is None:
        return None
    return json.loads(value) if field_type == "multi_choice" else value


async def get(cur: AsyncCursor, field_id: str, *, lock: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if lock else ""
    await cur.execute(
        f"SELECT {COLUMNS} FROM platform.custom_fields WHERE id = %s{suffix}",  # noqa: S608
        (field_id,),
    )
    return await cur.fetchone()


async def associations_of(
    cur: AsyncCursor, field_ids: list[str], company_scope: sql.Composable
) -> dict[str, list[dict[str, str]]]:
    """Active associations naming each field, by name; only those the caller may see."""
    found: dict[str, list[dict[str, str]]] = {f: [] for f in field_ids}
    if not field_ids:
        return found
    await cur.execute(
        sql.SQL(
            "SELECT f.field_id, a.id, a.name FROM platform.associations a"
            " CROSS JOIN LATERAL unnest(a.custom_field_ids) AS f(field_id)"
            " WHERE a.status = 1 AND f.field_id = ANY({ids}::text[])"
            " AND (a.company_id IS NULL OR EXISTS (SELECT 1 FROM platform.companies a_c"
            " WHERE a_c.id = a.company_id AND {scope}))"
            " ORDER BY lower(a.name), a.id"
        ).format(ids=sql.Literal(field_ids), scope=company_scope)
    )
    for row in await cur.fetchall():
        found[row["field_id"]].append({"id": row["id"], "name": row["name"]})
    return found


async def page(
    cur: AsyncCursor,
    *,
    status: int,
    search: str | None,
    field_type: str | None,
    mandatory: bool | None,
    show_in_app: bool | None,
    limit: int,
    offset: int,
    association_id: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = [sql.SQL("status = {}").format(sql.Literal(status))]
    if association_id:
        where.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM platform.associations fa WHERE fa.id = {}"
                " AND fa.custom_field_ids @> ARRAY[custom_fields.id::text])"
            ).format(sql.Literal(association_id))
        )
    if search:
        where.append(
            sql.SQL("(field_name ILIKE {s} OR display_name ILIKE {s})").format(
                s=sql.Literal(like_pattern(search))
            )
        )
    if field_type:
        where.append(sql.SQL("field_type = {}").format(sql.Literal(field_type)))
    if mandatory is not None:
        where.append(sql.SQL("mandatory = {}").format(sql.Literal(mandatory)))
    if show_in_app is not None:
        where.append(sql.SQL("show_in_app = {}").format(sql.Literal(show_in_app)))
    clause = sql.SQL(" AND ").join(where)
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM platform.custom_fields WHERE {}").format(clause)
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        sql.SQL(
            "SELECT {cols} FROM platform.custom_fields WHERE {where}"
            " ORDER BY field_name, id LIMIT {limit} OFFSET {offset}"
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
        "INSERT INTO platform.custom_fields (id, tenant_id, field_name, display_name,"  # noqa: S608
        " field_type, options, default_value, mandatory, show_in_app) VALUES (%(id)s,"
        " %(tenant_id)s, %(field_name)s, %(display_name)s, %(field_type)s, %(options)s,"
        f" %(default_value)s, %(mandatory)s, %(show_in_app)s) RETURNING {COLUMNS}",
        {**row, "options": Jsonb(row["options"])},
    )
    return await cur.fetchone()


async def update(cur: AsyncCursor, field_id: str, fields: dict[str, Any]) -> dict:
    values = {k: Jsonb(v) if k == "options" else v for k, v in fields.items()}
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in values
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.custom_fields SET {sets}, updated_at = now() WHERE id = %(id)s"
            " RETURNING {cols}"
        ).format(sets=sets, cols=sql.SQL(COLUMNS)),
        {**values, "id": field_id},
    )
    return await cur.fetchone()
