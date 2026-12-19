"""SQL for associations. Runs inside the request transaction; RLS limits rows to the tenant."""

from collections.abc import Sequence
from typing import Any

from psycopg import AsyncCursor, sql

from getaudits_platform.repo.companies import like_pattern

BASE_COLUMNS = (
    "id",
    "name",
    "applies_to",
    "checklist_ids",
    "checklist_department_ids",
    "checklist_tag_ids",
    "company_id",
    "location_ids",
    "custom_field_ids",
    "status",
    "created_at",
    "updated_at",
)
# Names of the company, locations and custom fields, so a list needs no second lookup.
RESOLVED = sql.SQL(
    "(SELECT json_build_object('id', c.id, 'name', c.name) FROM platform.companies c"
    " WHERE c.id = a.company_id) AS company,"
    " COALESCE((SELECT json_agg(json_build_object('id', l.id, 'name', l.name)"
    " ORDER BY l.name, l.id) FROM platform.locations l"
    " WHERE l.id = ANY(a.location_ids::bpchar[])), '[]'::json) AS locations,"
    " COALESCE((SELECT json_agg(json_build_object('id', f.id,"
    " 'label', COALESCE(f.display_name, f.field_name)) ORDER BY f.field_name, f.id)"
    " FROM platform.custom_fields f WHERE f.id = ANY(a.custom_field_ids::bpchar[])),"
    " '[]'::json) AS custom_fields"
)


def _select() -> sql.Composable:
    cols = sql.SQL(", ").join(sql.Identifier("a", c) for c in BASE_COLUMNS)
    return sql.SQL("SELECT {cols}, {resolved} FROM platform.associations a").format(
        cols=cols, resolved=RESOLVED
    )


async def get(cur: AsyncCursor, association_id: str, *, lock: bool = False) -> dict | None:
    query = _select() + sql.SQL(" WHERE a.id = %s")
    if lock:
        query = query + sql.SQL(" FOR UPDATE OF a")
    await cur.execute(query, (association_id,))
    return await cur.fetchone()


async def page(
    cur: AsyncCursor,
    company_scope: sql.Composable,
    *,
    status: int,
    search: str | None,
    company_id: str | None,
    location_id: str | None,
    custom_field_id: str | None,
    applies_to: str | None,
    limit: int,
    offset: int,
    checklist_id: str | None = None,
    checklist_department_ids: Sequence[str] = (),
    checklist_tag_ids: Sequence[str] = (),
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = [
        sql.SQL("a.status = {}").format(sql.Literal(status)),
        sql.SQL(
            "(a.company_id IS NULL OR EXISTS (SELECT 1 FROM platform.companies a_c"
            " WHERE a_c.id = a.company_id AND {}))"
        ).format(company_scope),
    ]
    if search:
        where.append(sql.SQL("a.name ILIKE {}").format(sql.Literal(like_pattern(search))))
    if company_id:
        where.append(sql.SQL("a.company_id = {}").format(sql.Literal(company_id)))
    if location_id:
        where.append(
            sql.SQL("a.location_ids @> ARRAY[{}]::text[]").format(sql.Literal(location_id))
        )
    if custom_field_id:
        where.append(
            sql.SQL("a.custom_field_ids @> ARRAY[{}]::text[]").format(sql.Literal(custom_field_id))
        )
    if applies_to:
        where.append(sql.SQL("a.applies_to = {}").format(sql.Literal(applies_to)))
    reach: list[sql.Composable] = []
    if checklist_id:
        reach.append(
            sql.SQL("a.checklist_ids @> ARRAY[{}]::text[]").format(sql.Literal(checklist_id))
        )
    if checklist_department_ids:
        reach.append(
            sql.SQL("a.checklist_department_ids && {}::text[]").format(
                sql.Literal(list(checklist_department_ids))
            )
        )
    if checklist_tag_ids:
        reach.append(
            sql.SQL("a.checklist_tag_ids && {}::text[]").format(
                sql.Literal(list(checklist_tag_ids))
            )
        )
    if reach:
        where.append(sql.SQL("({})").format(sql.SQL(" OR ").join(reach)))
    clause = sql.SQL(" AND ").join(where)
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM platform.associations a WHERE {}").format(clause)
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        _select()
        + sql.SQL(
            " WHERE {where} ORDER BY lower(a.name), a.id LIMIT {limit} OFFSET {offset}"
        ).format(where=clause, limit=sql.Literal(limit), offset=sql.Literal(offset))
    )
    return list(await cur.fetchall()), total


async def lock_names(cur: AsyncCursor, tenant_id: str) -> None:
    """Serialise name choice in a tenant, so two saves cannot both take the same number."""
    await cur.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"platform.associations:{tenant_id}",),
    )


async def free_name(cur: AsyncCursor, wanted: str, exclude_id: str | None) -> str:
    """`wanted`, or `wanted (n)` with the lowest free n from 2, ignoring case (FR-002-42)."""
    await cur.execute(
        "SELECT lower(btrim(name)) AS n FROM platform.associations"
        " WHERE left(lower(btrim(name)), length(%s)) = lower(%s) AND id IS DISTINCT FROM %s",
        (wanted, wanted, exclude_id),
    )
    taken = {row["n"] for row in await cur.fetchall()}
    if wanted.lower() not in taken:
        return wanted
    number = 2
    while f"{wanted} ({number})".lower() in taken:
        number += 1
    return f"{wanted} ({number})"


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> str:
    await cur.execute(
        "INSERT INTO platform.associations (id, tenant_id, name, applies_to, checklist_ids,"
        " checklist_department_ids, checklist_tag_ids, company_id, location_ids, custom_field_ids)"
        " VALUES (%(id)s, %(tenant_id)s, %(name)s, %(applies_to)s, %(checklist_ids)s,"
        " %(checklist_department_ids)s, %(checklist_tag_ids)s, %(company_id)s, %(location_ids)s,"
        " %(custom_field_ids)s)",
        row,
    )
    return row["id"]


async def update(cur: AsyncCursor, association_id: str, fields: dict[str, Any]) -> None:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.associations SET {sets}, updated_at = now() WHERE id = %(id)s"
        ).format(sets=sets),
        {**fields, "id": association_id},
    )


async def active_locations(cur: AsyncCursor, ids: list[str]) -> dict[str, dict]:
    await cur.execute(
        "SELECT id, company_id, status FROM platform.locations WHERE id = ANY(%s::bpchar[])",
        (ids,),
    )
    return {row["id"]: row for row in await cur.fetchall()}


async def field_rows(cur: AsyncCursor, ids: list[str]) -> dict[str, dict]:
    await cur.execute(
        "SELECT id, status, COALESCE(display_name, field_name) AS label"
        " FROM platform.custom_fields WHERE id = ANY(%s::bpchar[])",
        (ids,),
    )
    return {row["id"]: row for row in await cur.fetchall()}
