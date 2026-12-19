"""Helpers every actions route uses: the activity log, its pages and status names."""

from typing import Any

from getaudits_shared.activity import write_activity
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql

from getaudits_actions.access import ActionsContext
from getaudits_actions.schemas import ActivityOut

ACTIVE, ARCHIVED = 1, 2
STATUS_NAMES = {ACTIVE: "active", ARCHIVED: "archived"}
STATUS_CODES = {name: code for code, name in STATUS_NAMES.items()}


def like(text: str) -> str:
    """Text for ILIKE with its wildcards taken literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def log(
    ctx: ActionsContext,
    action: str,
    entity_type: str,
    entity_id: str,
    after: dict[str, Any] | None,
    before: dict[str, Any] | None = None,
) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="actions",
        user_name=ctx.user_name,
    )


async def activity_page(
    ctx: ActionsContext, entity_type: str, entity_id: str | None, params: PageParams
) -> Page[ActivityOut]:
    """Newest first; one entity's log, or every entity of the type (a settings change log)."""
    where = sql.SQL("entity_type = {}").format(sql.Literal(entity_type))
    if entity_id is not None:
        where = sql.SQL("{} AND entity_id = {}").format(where, sql.Literal(entity_id))
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM actions.activity_log WHERE {}").format(where)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT id, at, action, entity_id, user_id, user_name, before, after"
            " FROM actions.activity_log WHERE {} ORDER BY at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(where),
        (params.size, params.offset),
    )
    rows = await ctx.cur.fetchall()
    return Page[ActivityOut].build([ActivityOut.model_validate(r) for r in rows], total, params)
