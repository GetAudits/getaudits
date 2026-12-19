"""Favourites and reads for other modules (003 T9). Row-level security limits every query."""

from typing import Any

from getaudits_shared.access_grant import ChecklistScope
from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_forms.repo.checklists import (
    ACTIVE,
    ARCHIVED,
    PUBLISHED,
    like_pattern,
    scope_part,
)
from getaudits_forms.schemas import PublishedQuery

MAX_FAVOURITES = 200  # per user

_FAVOURITE = "SELECT id, name, field_type, settings, updated_at FROM forms.favourites"


async def favourites(cur: AsyncCursor, user_id: str) -> list[dict]:
    await cur.execute(
        _FAVOURITE + " WHERE user_id = %s AND status = %s ORDER BY lower(name), id",
        (user_id, ACTIVE),
    )
    return list(await cur.fetchall())


async def favourite_count(cur: AsyncCursor, user_id: str) -> int:
    await cur.execute(
        "SELECT count(*) AS n FROM forms.favourites WHERE user_id = %s AND status = %s",
        (user_id, ACTIVE),
    )
    return (await cur.fetchone())["n"]


async def own_favourite(cur: AsyncCursor, favourite_id: str, user_id: str) -> dict | None:
    await cur.execute(
        _FAVOURITE + " WHERE id = %s AND user_id = %s AND status = %s FOR UPDATE",
        (favourite_id, user_id, ACTIVE),
    )
    return await cur.fetchone()


async def insert_favourite(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    favourite_id: str,
    user_id: str,
    name: str,
    field_type: str,
    settings: dict[str, Any],
) -> None:
    await cur.execute(
        "INSERT INTO forms.favourites (id, tenant_id, user_id, name, field_type, settings)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        (favourite_id, tenant_id, user_id, name, field_type, Jsonb(settings)),
    )


async def rename_favourite(cur: AsyncCursor, favourite_id: str, name: str) -> None:
    await cur.execute(
        "UPDATE forms.favourites SET name = %s, updated_at = now() WHERE id = %s",
        (name, favourite_id),
    )


async def archive_favourite(cur: AsyncCursor, favourite_id: str) -> None:
    await cur.execute(
        "UPDATE forms.favourites SET status = %s, updated_at = now() WHERE id = %s",
        (ARCHIVED, favourite_id),
    )


_PUBLISHED = """
SELECT c.id AS checklist_id, c.name, c.department_ids, c.tag_ids,
       v.id AS version_id, v.number, v.question_count, v.section_count,
       v.max_score::float AS max_score, v.published_at
FROM forms.checklists c
JOIN forms.checklist_versions v ON v.tenant_id = c.tenant_id AND v.id = c.published_version_id
"""


async def published(
    cur: AsyncCursor, q: PublishedQuery, scope: ChecklistScope | None
) -> tuple[list[dict], int]:
    """Active checklists in use, with their published version (FR-003-35)."""
    parts = ["c.status = %s", "c.in_use"]
    params: list[Any] = [ACTIVE]
    if scope is not None:
        part, values = scope_part(scope)
        parts.append(part)
        params += values
    if q.search:
        parts.append("(c.name ILIKE %s OR c.description ILIKE %s)")
        params += [like_pattern(q.search)] * 2
    where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(sql.SQL(p) for p in parts)
    await cur.execute(
        sql.SQL(
            "SELECT count(*) AS n FROM forms.checklists c JOIN forms.checklist_versions v"
            " ON v.tenant_id = c.tenant_id AND v.id = c.published_version_id"
        )
        + where,
        params,
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        sql.SQL(_PUBLISHED) + where + sql.SQL(" ORDER BY lower(c.name), c.id LIMIT %s OFFSET %s"),
        [*params, q.size, q.offset],
    )
    return list(await cur.fetchall()), total


async def published_version(cur: AsyncCursor, version_id: str) -> dict | None:
    """Any published version by id, also of archived or unpublished checklists: audits keep
    pointing at the version they used."""
    await cur.execute(
        "SELECT c.id AS checklist_id, c.name, c.department_ids, c.tag_ids,"
        " v.id AS version_id, v.number, v.question_count, v.section_count,"
        " v.max_score::float AS max_score, v.published_at, v.content"
        " FROM forms.checklist_versions v JOIN forms.checklists c"
        " ON c.tenant_id = v.tenant_id AND c.id = v.checklist_id"
        " WHERE v.id = %s AND v.state = %s",
        (version_id, PUBLISHED),
    )
    return await cur.fetchone()


async def add_department(
    cur: AsyncCursor, checklist_id: str, department_id: str, user_id: str
) -> None:
    await cur.execute(
        "UPDATE forms.checklists SET department_ids = array_append(department_ids, %s),"
        " updated_by = %s, updated_at = now()"
        " WHERE id = %s AND NOT (%s = ANY(department_ids))",
        (department_id, user_id, checklist_id, department_id),
    )
