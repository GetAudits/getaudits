"""Assignee rules (006 T6; FR-006-20, FR-006-24; plan A9).

A rule names who gets actions raised at its locations or from its checklists. The most specific
active rule applies (`matching.matching_rule`); one active rule may be the default, which applies
when nothing else matches and cannot be archived.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql
from psycopg.types.json import Jsonb

from getaudits_actions import matching
from getaudits_actions.access import (
    CREATE,
    SETTINGS_ARCHIVE,
    SETTINGS_CREATE,
    SETTINGS_EDIT,
    SETTINGS_VIEW,
    ActionsContext,
    Context,
    path_id,
)
from getaudits_actions.routes.common import (
    ACTIVE,
    ARCHIVED,
    STATUS_CODES,
    STATUS_NAMES,
    activity_page,
    log,
)
from getaudits_actions.schemas import ActivityOut, Assignee, Id, RuleIn, RuleOut, RuleType

router = APIRouter(prefix="/assignee-rules", tags=["assignee rules"])
ENTITY = "assignee_rule"


def rule_out(row: dict[str, Any]) -> RuleOut:
    return RuleOut(
        id=row["id"],
        name=row["name"],
        rule_type=row["rule_type"],
        location_ids=list(row["location_ids"]),
        checklist_ids=list(row["checklist_ids"]),
        assignees=[Assignee.model_validate(a) for a in row["assignees"]],
        is_default=row["is_default"],
        status=STATUS_NAMES[row["status"]],
        created_by_name=row["created_by_name"],
        updated_by_name=row["updated_by_name"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def snapshot(row: dict[str, Any]) -> dict[str, Any]:
    out = rule_out(row).model_dump(mode="json", by_alias=True)
    for key in ("createdAt", "updatedAt", "createdByName", "updatedByName"):
        out.pop(key)
    return out


def _columns(body: RuleIn) -> dict[str, Any]:
    return {
        "name": body.name,
        "rule_type": body.rule_type,
        "location_ids": body.location_ids,
        "checklist_ids": body.checklist_ids,
        "assignees": Jsonb([a.model_dump(mode="json", by_alias=True) for a in body.assignees]),
    }


PLAIN = "SELECT * FROM actions.assignee_rules WHERE id = %s"
LOCKED = PLAIN + " FOR UPDATE"


async def _load(ctx: ActionsContext, rule_id: str, *, lock: bool = False) -> dict:
    rid = path_id(rule_id, "Assignee rule")
    await ctx.cur.execute(
        LOCKED if lock else PLAIN,
        (rid,),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Assignee rule not found")
    return row


@router.get("", response_model=Page[RuleOut], summary="List assignee rules")
async def list_rules(
    ctx: Context,
    status: Literal["active", "archived"] = "active",
    rule_type: Annotated[RuleType | None, Query(alias="ruleType")] = None,
    search: Annotated[str, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[RuleOut]:
    ctx.require(SETTINGS_VIEW)
    params = PageParams(page=page, size=size)
    parts = [sql.SQL("status = {}").format(sql.Literal(STATUS_CODES[status]))]
    if rule_type is not None:
        parts.append(sql.SQL("rule_type = {}").format(sql.Literal(rule_type)))
    if search.strip():
        text = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        parts.append(sql.SQL("name ILIKE {}").format(sql.Literal(f"%{text}%")))
    where = sql.SQL(" AND ").join(parts)
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM actions.assignee_rules WHERE {}").format(where)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT * FROM actions.assignee_rules WHERE {}"
            " ORDER BY is_default DESC, lower(name), id LIMIT {} OFFSET {}"
        ).format(where, sql.Literal(params.size), sql.Literal(params.offset))
        # No parameters: the search pattern is a literal whose `%` must not read as one.
    )
    rows = await ctx.cur.fetchall()
    return Page[RuleOut].build([rule_out(r) for r in rows], total, params)


@router.post("", response_model=RuleOut, status_code=201, summary="Add an assignee rule")
async def create_rule(ctx: Context, body: RuleIn) -> RuleOut:
    ctx.require(SETTINGS_CREATE)
    columns = _columns(body) | {
        "tenant_id": ctx.tenant_id,
        "id": new_id(),
        "created_by": ctx.user_id,
        "created_by_name": ctx.user_name,
        "updated_by": ctx.user_id,
        "updated_by_name": ctx.user_name,
    }
    await ctx.cur.execute(
        sql.SQL("INSERT INTO actions.assignee_rules ({}) VALUES ({}) RETURNING *").format(
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        ),
        tuple(columns.values()),
    )
    row = await ctx.cur.fetchone()
    await log(ctx, "create", ENTITY, row["id"], snapshot(row))
    return rule_out(row)


@router.get(
    "/activity", response_model=Page[ActivityOut], summary="Change log of every assignee rule"
)
async def all_activity(
    ctx: Context,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ActivityOut]:
    ctx.require(SETTINGS_VIEW)
    return await activity_page(ctx, ENTITY, None, PageParams(page=page, size=size))


@router.get(
    "/match",
    response_model=RuleOut | None,
    summary="The assignee rule that applies at a location (FR-006-24)",
)
async def match_rule(
    ctx: Context,
    location_id: Annotated[Id, Query(alias="locationId")],
    checklist_id: Annotated[Id | None, Query(alias="checklistId")] = None,
) -> RuleOut | None:
    if not (ctx.has(CREATE) or ctx.has(SETTINGS_VIEW)):
        raise ApiError(403, "forbidden", "Not allowed to raise actions or view their settings")
    row = await matching.matching_rule(ctx.cur, checklist_id, location_id)
    return rule_out(row) if row else None


@router.get("/{rule_id}", response_model=RuleOut, summary="One assignee rule")
async def get_rule(ctx: Context, rule_id: str) -> RuleOut:
    ctx.require(SETTINGS_VIEW)
    return rule_out(await _load(ctx, rule_id))


@router.put("/{rule_id}", response_model=RuleOut, summary="Change an assignee rule")
async def update_rule(ctx: Context, rule_id: str, body: RuleIn) -> RuleOut:
    ctx.require(SETTINGS_EDIT)
    before = await _load(ctx, rule_id, lock=True)
    if before["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore this rule before changing it")
    columns = _columns(body) | {"updated_by": ctx.user_id, "updated_by_name": ctx.user_name}
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE actions.assignee_rules SET {}, updated_at = now() WHERE id = %s RETURNING *"
        ).format(
            sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder()) for c in columns
            )
        ),
        (*columns.values(), before["id"]),
    )
    after = await ctx.cur.fetchone()
    await log(ctx, "update", ENTITY, after["id"], snapshot(after), snapshot(before))
    return rule_out(after)


async def _set_status(ctx: ActionsContext, rule_id: str, status: int) -> dict:
    before = await _load(ctx, rule_id, lock=True)
    if before["status"] == status:
        raise ApiError(409, STATUS_NAMES[status], f"This rule is already {STATUS_NAMES[status]}")
    if status == ARCHIVED and before["is_default"]:
        raise ApiError(
            409,
            "default_cannot_archive",
            "The default rule cannot be archived; make another rule the default first",
        )
    await ctx.cur.execute(
        "UPDATE actions.assignee_rules SET status = %s, updated_by = %s, updated_by_name = %s,"
        " updated_at = now() WHERE id = %s RETURNING *",
        (status, ctx.user_id, ctx.user_name, before["id"]),
    )
    after = await ctx.cur.fetchone()
    action = "archive" if status == ARCHIVED else "restore"
    await log(
        ctx,
        action,
        ENTITY,
        after["id"],
        {"status": STATUS_NAMES[status]},
        {"status": STATUS_NAMES[before["status"]]},
    )
    return after


@router.post("/{rule_id}/archive", response_model=RuleOut, summary="Archive an assignee rule")
async def archive_rule(ctx: Context, rule_id: str) -> RuleOut:
    ctx.require(SETTINGS_ARCHIVE)
    return rule_out(await _set_status(ctx, rule_id, ARCHIVED))


@router.post("/{rule_id}/restore", response_model=RuleOut, summary="Restore an assignee rule")
async def restore_rule(ctx: Context, rule_id: str) -> RuleOut:
    ctx.require(SETTINGS_ARCHIVE)
    return rule_out(await _set_status(ctx, rule_id, ACTIVE))


@router.post(
    "/{rule_id}/make-default", response_model=RuleOut, summary="Make this the default rule"
)
async def make_default(ctx: Context, rule_id: str) -> RuleOut:
    ctx.require(SETTINGS_EDIT)
    target = await _load(ctx, rule_id, lock=True)
    if target["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore this rule before making it the default")
    if target["is_default"]:
        return rule_out(target)
    await ctx.cur.execute(
        "UPDATE actions.assignee_rules SET is_default = false, updated_at = now()"
        " WHERE is_default AND status = 1 RETURNING id"
    )
    previous = [r["id"] for r in await ctx.cur.fetchall()]
    await ctx.cur.execute(
        "UPDATE actions.assignee_rules SET is_default = true, updated_by = %s,"
        " updated_by_name = %s, updated_at = now() WHERE id = %s RETURNING *",
        (ctx.user_id, ctx.user_name, target["id"]),
    )
    after = await ctx.cur.fetchone()
    await log(
        ctx,
        "make_default",
        ENTITY,
        after["id"],
        {"isDefault": True},
        {"isDefault": False, "previousDefault": previous[0] if previous else None},
    )
    return rule_out(after)


@router.get(
    "/{rule_id}/activity", response_model=Page[ActivityOut], summary="Change log of one rule"
)
async def rule_activity(
    ctx: Context,
    rule_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ActivityOut]:
    ctx.require(SETTINGS_VIEW)
    row = await _load(ctx, rule_id)
    return await activity_page(ctx, ENTITY, row["id"], PageParams(page=page, size=size))
