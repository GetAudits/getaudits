"""Checklists and their versions (003 T7). Row-level security limits every query to the tenant."""

from typing import Any

from getaudits_shared.access_grant import ChecklistScope
from getaudits_shared.checklist import Content, counts, max_score
from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_forms.schemas import ChecklistQuery

ACTIVE, ARCHIVED = 1, 2
DRAFT, PUBLISHED = 1, 2

_SELECT = """
SELECT c.id, c.name, c.description, c.tag_ids, c.department_ids, c.owner_user_id, c.owner_name,
       c.status, c.in_use, c.published_version_id, c.draft_version_id, c.created_at, c.updated_at,
       c.source_template_id, c.source_template_version, c.ai_drafted,
       p.number AS published_number,
       coalesce(d.question_count, p.question_count, 0) AS question_count,
       coalesce(d.section_count, p.section_count, 0) AS section_count,
       coalesce(d.max_score, p.max_score, 0)::float AS max_score
FROM forms.checklists c
LEFT JOIN forms.checklist_versions p
       ON p.tenant_id = c.tenant_id AND p.id = c.published_version_id
LEFT JOIN forms.checklist_versions d
       ON d.tenant_id = c.tenant_id AND d.id = c.draft_version_id
"""

_STATUS = {
    "published": "c.published_version_id IS NOT NULL",
    "draft": "c.published_version_id IS NULL",
    "changes": "c.published_version_id IS NOT NULL AND c.draft_version_id IS NOT NULL",
}
_ORDER = {
    "updated": "c.updated_at DESC, c.id",
    "name": "lower(c.name), c.id",
    "used": "lower(c.name), c.id",  # audit counts arrive with feature 005 (FR-003-02)
}


def like_pattern(text: str) -> str:
    """A LIKE pattern matching `text` anywhere, with its own wildcards taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


SCOPE_SQL = "(c.id = ANY(%s) OR c.department_ids && %s::text[] OR c.tag_ids && %s::text[])"


def scope_part(scope: ChecklistScope) -> tuple[str, list[Any]]:
    """WHERE part for checklists in scope by id, department or tag (002 plan A18)."""
    return SCOPE_SQL, [sorted(scope.ids), sorted(scope.department_ids), sorted(scope.tag_ids)]


def _where(q: ChecklistQuery, scope: ChecklistScope | None) -> tuple[sql.Composable, list[Any]]:
    parts = ["c.status = %s"]
    params: list[Any] = [ARCHIVED if q.archived else ACTIVE]
    if scope is not None:
        part, values = scope_part(scope)
        parts.append(part)
        params += values
    if q.search:
        parts.append("(c.name ILIKE %s OR c.description ILIKE %s)")
        params += [like_pattern(q.search)] * 2
    if q.status:
        parts.append(_STATUS[q.status])
    if q.department:
        parts.append("%s = ANY(c.department_ids)")
        params.append(q.department)
    if q.tag:
        parts.append("%s = ANY(c.tag_ids)")
        params.append(q.tag)
    if q.owner:
        parts.append("c.owner_user_id = %s")
        params.append(q.owner)
    # Every part is fixed text from this module; values travel as parameters.
    return sql.SQL(" WHERE ") + sql.SQL(" AND ").join(sql.SQL(p) for p in parts), params


async def list_checklists(
    cur: AsyncCursor, q: ChecklistQuery, scope: ChecklistScope | None
) -> tuple[list[dict], int]:
    where, params = _where(q, scope)
    await cur.execute(sql.SQL("SELECT count(*) AS n FROM forms.checklists c") + where, params)
    total = (await cur.fetchone())["n"]
    query = (
        sql.SQL(_SELECT)
        + where
        + sql.SQL(" ORDER BY ")
        + sql.SQL(_ORDER[q.sort])
        + sql.SQL(" LIMIT %s OFFSET %s")
    )
    await cur.execute(query, [*params, q.size, q.offset])
    return list(await cur.fetchall()), total


async def get_checklist(cur: AsyncCursor, checklist_id: str) -> dict | None:
    await cur.execute(sql.SQL(_SELECT) + sql.SQL(" WHERE c.id = %s"), (checklist_id,))
    return await cur.fetchone()


async def lock_checklist(cur: AsyncCursor, checklist_id: str) -> dict | None:
    """The checklist row itself, locked for the rest of the transaction."""
    await cur.execute("SELECT * FROM forms.checklists WHERE id = %s FOR UPDATE", (checklist_id,))
    return await cur.fetchone()


async def name_taken(cur: AsyncCursor, name: str, except_id: str | None = None) -> bool:
    """BR-003-01: unique among active checklists, ignoring case."""
    await cur.execute(
        "SELECT 1 FROM forms.checklists WHERE status = %s AND lower(name) = lower(%s)"
        " AND id IS DISTINCT FROM %s",
        (ACTIVE, name, except_id),
    )
    return await cur.fetchone() is not None


async def active_names_like(cur: AsyncCursor, prefix: str) -> set[str]:
    """Lower-case active names starting with `prefix`, for numbering copies."""
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    await cur.execute(
        "SELECT lower(name) AS name FROM forms.checklists WHERE status = %s AND name ILIKE %s",
        (ACTIVE, f"{escaped}%"),
    )
    return {row["name"] for row in await cur.fetchall()}


async def insert_checklist(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    checklist_id: str,
    version_id: str,
    details: dict[str, Any],
    owner_id: str,
    owner_name: str,
    content: Content,
) -> None:
    """A new active checklist whose only version is a draft with `content`."""
    await cur.execute(
        "INSERT INTO forms.checklists (id, tenant_id, name, description, tag_ids, department_ids,"
        " owner_user_id, owner_name, draft_version_id, created_by, updated_by, source_template_id,"
        " source_template_version, ai_drafted)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            checklist_id,
            tenant_id,
            details["name"],
            details["description"],
            details["tag_ids"],
            details["department_ids"],
            owner_id,
            owner_name,
            version_id,
            owner_id,
            owner_id,
            details.get("source_template_id"),
            details.get("source_template_version"),
            bool(details.get("ai_drafted")),
        ),
    )
    await insert_draft(cur, tenant_id, checklist_id, version_id, content)


async def update_details(
    cur: AsyncCursor, checklist_id: str, details: dict[str, Any], user_id: str
) -> None:
    await cur.execute(
        "UPDATE forms.checklists SET name = %s, description = %s, tag_ids = %s,"
        " department_ids = %s, updated_by = %s, updated_at = now() WHERE id = %s",
        (
            details["name"],
            details["description"],
            details["tag_ids"],
            details["department_ids"],
            user_id,
            checklist_id,
        ),
    )


async def set_status(cur: AsyncCursor, checklist_id: str, status: int, user_id: str) -> None:
    await cur.execute(
        "UPDATE forms.checklists SET status = %s, updated_by = %s, updated_at = now()"
        " WHERE id = %s",
        (status, user_id, checklist_id),
    )


async def latest_content(cur: AsyncCursor, checklist: dict) -> Content:
    """The draft if there is one, else the published version (FR-003-05)."""
    version_id = checklist["draft_version_id"] or checklist["published_version_id"]
    await cur.execute("SELECT content FROM forms.checklist_versions WHERE id = %s", (version_id,))
    return Content.model_validate((await cur.fetchone())["content"])


_VERSION = (
    "SELECT id, checklist_id, number, state, revision, content, question_count, section_count,"
    " max_score::float AS max_score, published_at, published_by_name, updated_at"
    " FROM forms.checklist_versions"
)


def _stored(content: Content) -> tuple[Jsonb, int, int, float]:
    questions, sections = counts(content)
    return (
        Jsonb(content.model_dump(mode="json", by_alias=True)),
        questions,
        sections,
        max_score(content),
    )


async def get_version(cur: AsyncCursor, version_id: str) -> dict | None:
    await cur.execute(_VERSION + " WHERE id = %s", (version_id,))
    return await cur.fetchone()


async def version_by_number(cur: AsyncCursor, checklist_id: str, number: int) -> dict | None:
    await cur.execute(_VERSION + " WHERE checklist_id = %s AND number = %s", (checklist_id, number))
    return await cur.fetchone()


async def published_versions(cur: AsyncCursor, checklist_id: str) -> list[dict]:
    await cur.execute(
        _VERSION + " WHERE checklist_id = %s AND state = %s ORDER BY number DESC",
        (checklist_id, PUBLISHED),
    )
    return list(await cur.fetchall())


async def insert_draft(
    cur: AsyncCursor, tenant_id: str, checklist_id: str, version_id: str, content: Content
) -> None:
    await cur.execute(
        "INSERT INTO forms.checklist_versions (id, tenant_id, checklist_id, content,"
        " question_count, section_count, max_score) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (version_id, tenant_id, checklist_id, *_stored(content)),
    )


async def clear_ai_drafted(cur: AsyncCursor, checklist_id: str) -> None:
    """A person saved an edit or published: the AI draft label goes (FR-010-07)."""
    await cur.execute(
        "UPDATE forms.checklists SET ai_drafted = false WHERE id = %s AND ai_drafted",
        (checklist_id,),
    )


async def save_draft(cur: AsyncCursor, version_id: str, content: Content) -> None:
    """Replace a draft's content and move it to the next revision."""
    await cur.execute(
        "UPDATE forms.checklist_versions SET content = %s, question_count = %s,"
        " section_count = %s, max_score = %s, revision = revision + 1, updated_at = now()"
        " WHERE id = %s AND state = %s",
        (*_stored(content), version_id, DRAFT),
    )


async def next_number(cur: AsyncCursor, checklist_id: str) -> int:
    await cur.execute(
        "SELECT coalesce(max(number), 0) + 1 AS n FROM forms.checklist_versions"
        " WHERE checklist_id = %s",
        (checklist_id,),
    )
    return (await cur.fetchone())["n"]


async def publish_version(
    cur: AsyncCursor, version_id: str, number: int, user_id: str, user_name: str
) -> None:
    await cur.execute(
        "UPDATE forms.checklist_versions SET state = %s, number = %s, published_at = now(),"
        " published_by = %s, published_by_name = %s, updated_at = now() WHERE id = %s",
        (PUBLISHED, number, user_id, user_name, version_id),
    )


async def set_versions(
    cur: AsyncCursor,
    checklist_id: str,
    user_id: str,
    *,
    draft_version_id: str | None,
    published_version_id: str | None,
    in_use: bool,
) -> None:
    await cur.execute(
        "UPDATE forms.checklists SET draft_version_id = %s, published_version_id = %s,"
        " in_use = %s, updated_by = %s, updated_at = now() WHERE id = %s",
        (draft_version_id, published_version_id, in_use, user_id, checklist_id),
    )
