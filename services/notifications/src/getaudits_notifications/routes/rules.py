"""Distribution rules (006 T24; FR-006-31, 33; BR-006-07).

A rule names checklists and locations (an empty list means all), its recipients and an active
email template. When a report is ready, every active matching rule sends it (`notices.py`).
Reading needs `distribution:portal:view`, creating `...:create`, editing (with the version read)
`...:edit`, archiving and restoring `...:archive`. Every change writes the activity log.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

from getaudits_notifications.access import (
    DISTRIBUTION,
    RULE_ARCHIVE,
    RULE_CREATE,
    RULE_EDIT,
    RULE_VIEW,
    Context,
    NotificationsContext,
    path_id,
)
from getaudits_notifications.routes.common import (
    MAX_PEOPLE,
    Camel,
    CamelIn,
    HexId,
    Recipients,
    RecipientsOut,
    log,
)

router = APIRouter(prefix="/distribution-rules", tags=["distribution rules"])

COLUMNS = sql.SQL(
    "r.id, r.name, r.checklist_ids, r.location_ids, r.recipients, r.template_id,"
    " t.name AS template_name, r.active, r.archived, r.version, r.created_at, r.updated_at"
)
FROM = sql.SQL(
    " FROM notifications.distribution_rules r"
    " JOIN notifications.templates t ON t.id = r.template_id"
)


class RuleIn(CamelIn):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    checklist_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    location_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    recipients: Recipients
    template_id: HexId
    active: bool = True


class RuleEdit(RuleIn):
    version: int = Field(ge=1)


class RuleOut(Camel):
    id: str
    name: str
    checklist_ids: list[str]
    location_ids: list[str]
    recipients: RecipientsOut
    template_id: str
    template_name: str
    active: bool
    archived: bool
    version: int
    created_at: datetime
    updated_at: datetime


class RuleList(Camel):
    items: list[RuleOut]


def _out(row: dict) -> RuleOut:
    return RuleOut.model_validate({**row, "recipients": RecipientsOut(**(row["recipients"] or {}))})


def _summary(row: dict) -> dict:
    return {
        "name": row["name"],
        "checklistIds": list(row["checklist_ids"]),
        "locationIds": list(row["location_ids"]),
        "recipients": row["recipients"],
        "templateId": row["template_id"],
        "active": row["active"],
        "archived": row["archived"],
    }


async def _one(ctx: NotificationsContext, rule_id: str, *, lock: bool = False) -> dict:
    query = sql.SQL("SELECT {}{} WHERE r.id = %s{}").format(
        COLUMNS, FROM, sql.SQL(" FOR UPDATE OF r") if lock else sql.SQL("")
    )
    await ctx.cur.execute(query, (rule_id,))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Distribution rule not found")
    return row


async def _check(ctx: NotificationsContext, body: RuleIn) -> None:
    if body.recipients.empty():
        raise ApiError(422, "no_recipients", "Choose at least one recipient")
    await ctx.cur.execute(
        "SELECT archived FROM notifications.templates WHERE id = %s", (body.template_id,)
    )
    row = await ctx.cur.fetchone()
    if row is None or row["archived"]:
        raise ApiError(422, "unknown_template", "Choose an active email template")


@router.get("", response_model=RuleList, response_model_by_alias=True)
async def list_rules(ctx: Context, archived: Annotated[bool, Query()] = False) -> RuleList:
    ctx.require(RULE_VIEW, DISTRIBUTION)
    await ctx.cur.execute(
        sql.SQL("SELECT {}{} WHERE r.archived = %s ORDER BY lower(r.name), r.id").format(
            COLUMNS, FROM
        ),
        (archived,),
    )
    return RuleList(items=[_out(r) for r in await ctx.cur.fetchall()])


@router.get("/{rule_id}", response_model=RuleOut, response_model_by_alias=True)
async def get_rule(ctx: Context, rule_id: str) -> RuleOut:
    ctx.require(RULE_VIEW, DISTRIBUTION)
    return _out(await _one(ctx, path_id(rule_id, "Distribution rule")))


@router.post("", status_code=201, response_model=RuleOut, response_model_by_alias=True)
async def create_rule(ctx: Context, body: RuleIn) -> RuleOut:
    ctx.require(RULE_CREATE, DISTRIBUTION)
    await _check(ctx, body)
    rule_id = new_id()
    await ctx.cur.execute(
        "INSERT INTO notifications.distribution_rules (tenant_id, id, name, checklist_ids,"
        " location_ids, recipients, template_id, active, created_by, updated_by, created_at,"
        " updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            ctx.tenant_id,
            rule_id,
            body.name,
            list(dict.fromkeys(body.checklist_ids)),
            list(dict.fromkeys(body.location_ids)),
            Jsonb(body.recipients.stored()),
            body.template_id,
            body.active,
            ctx.user_id,
            ctx.user_id,
            ctx.now,
            ctx.now,
        ),
    )
    row = await _one(ctx, rule_id)
    await log(ctx, "create", "distribution_rule", rule_id, None, _summary(row))
    return _out(row)


@router.put("/{rule_id}", response_model=RuleOut, response_model_by_alias=True)
async def edit_rule(ctx: Context, rule_id: str, body: RuleEdit) -> RuleOut:
    ctx.require(RULE_EDIT, DISTRIBUTION)
    rule_id = path_id(rule_id, "Distribution rule")
    before = await _one(ctx, rule_id, lock=True)
    if before["archived"]:
        raise ApiError(409, "archived", "Restore the rule before editing it")
    if before["version"] != body.version:
        raise ApiError(409, "version_conflict", "Someone saved this rule after you opened it")
    await _check(ctx, body)
    await ctx.cur.execute(
        "UPDATE notifications.distribution_rules SET name = %s, checklist_ids = %s,"
        " location_ids = %s, recipients = %s, template_id = %s, active = %s,"
        " version = version + 1, updated_by = %s, updated_at = %s WHERE id = %s",
        (
            body.name,
            list(dict.fromkeys(body.checklist_ids)),
            list(dict.fromkeys(body.location_ids)),
            Jsonb(body.recipients.stored()),
            body.template_id,
            body.active,
            ctx.user_id,
            ctx.now,
            rule_id,
        ),
    )
    row = await _one(ctx, rule_id)
    await log(ctx, "update", "distribution_rule", rule_id, _summary(before), _summary(row))
    return _out(row)


async def _set_archived(ctx: NotificationsContext, rule_id: str, archived: bool) -> dict:
    ctx.require(RULE_ARCHIVE, DISTRIBUTION)
    rule_id = path_id(rule_id, "Distribution rule")
    before = await _one(ctx, rule_id, lock=True)
    if before["archived"] == archived:
        return before
    await ctx.cur.execute(
        "UPDATE notifications.distribution_rules SET archived = %s, version = version + 1,"
        " updated_by = %s, updated_at = %s WHERE id = %s",
        (archived, ctx.user_id, ctx.now, rule_id),
    )
    row = await _one(ctx, rule_id)
    action = "archive" if archived else "restore"
    await log(ctx, action, "distribution_rule", rule_id, _summary(before), _summary(row))
    return row


@router.post("/{rule_id}/archive", response_model=RuleOut, response_model_by_alias=True)
async def archive_rule(ctx: Context, rule_id: str) -> RuleOut:
    return _out(await _set_archived(ctx, rule_id, True))


@router.post("/{rule_id}/restore", response_model=RuleOut, response_model_by_alias=True)
async def restore_rule(ctx: Context, rule_id: str) -> RuleOut:
    return _out(await _set_archived(ctx, rule_id, False))
