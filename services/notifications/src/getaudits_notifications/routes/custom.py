"""Custom notifications (006 T24; FR-006-35).

An administrator defines the feature, a trigger, a scope (empty lists mean all), recipients,
channels and, for actions, an escalation to a second recipient list after a number of hours
without the action moving. Reading needs `notification_setting:portal:view`, creating
`...:create`, editing (with the version read) `...:edit`, archiving and restoring `...:archive`.
Every change writes the activity log. Audit triggers are matched in `notices.py`; overdue days
and escalations are run by the T25 sweeper.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

from getaudits_notifications.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    VIEW,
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

router = APIRouter(prefix="/custom-notifications", tags=["custom notifications"])

COLUMNS = sql.SQL(
    "id, name, feature, trigger, scope, recipients, channels, escalation, enabled, archived,"
    " version, created_at, updated_at"
)
Channel = Literal["in_app", "email"]
# Which trigger belongs to which feature.
TRIGGERS = {"score_below": "audits", "failed_question": "audits", "overdue_days": "actions"}


class Trigger(CamelIn):
    type: Literal["score_below", "failed_question", "overdue_days"]
    value: float | None = Field(default=None, ge=0, le=100)
    question_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    days: int | None = Field(default=None, ge=1, le=365)

    def stored(self) -> dict:
        if self.type == "score_below":
            return {"type": self.type, "value": self.value}
        if self.type == "failed_question":
            return {"type": self.type, "question_ids": list(dict.fromkeys(self.question_ids))}
        return {"type": self.type, "days": self.days}


class Scope(CamelIn):
    company_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    location_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    checklist_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)
    department_ids: list[HexId] = Field(default_factory=list, max_length=MAX_PEOPLE)

    def stored(self) -> dict:
        return {k: list(dict.fromkeys(v)) for k, v in self.model_dump().items()}


class Escalation(CamelIn):
    after_hours: int = Field(ge=1, le=24 * 30)
    recipients: Recipients


class CustomIn(CamelIn):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    feature: Literal["audits", "actions"]
    trigger: Trigger
    scope: Scope = Field(default_factory=Scope)
    recipients: Recipients
    channels: list[Channel] = Field(min_length=1, max_length=2)
    escalation: Escalation | None = None
    enabled: bool = True


class CustomEdit(CustomIn):
    version: int = Field(ge=1)


class TriggerOut(Camel):
    type: str
    value: float | None = None
    question_ids: list[str] = Field(default_factory=list)
    days: int | None = None


class ScopeOut(Camel):
    company_ids: list[str] = Field(default_factory=list)
    location_ids: list[str] = Field(default_factory=list)
    checklist_ids: list[str] = Field(default_factory=list)
    department_ids: list[str] = Field(default_factory=list)


class EscalationOut(Camel):
    after_hours: int
    recipients: RecipientsOut


class CustomOut(Camel):
    id: str
    name: str
    feature: str
    trigger: TriggerOut
    scope: ScopeOut
    recipients: RecipientsOut
    channels: list[str]
    escalation: EscalationOut | None
    enabled: bool
    archived: bool
    version: int
    created_at: datetime
    updated_at: datetime


class CustomList(Camel):
    items: list[CustomOut]


def _out(row: dict) -> CustomOut:
    escalation = row["escalation"]
    return CustomOut.model_validate(
        {
            **row,
            "trigger": TriggerOut(**row["trigger"]),
            "scope": ScopeOut(**(row["scope"] or {})),
            "recipients": RecipientsOut(**(row["recipients"] or {})),
            "escalation": (
                EscalationOut(
                    after_hours=escalation["after_hours"],
                    recipients=RecipientsOut(**escalation["recipients"]),
                )
                if escalation
                else None
            ),
        }
    )


def _summary(row: dict) -> dict:
    keys = ("name", "feature", "trigger", "scope", "recipients", "channels", "escalation")
    return {**{k: row[k] for k in keys}, "enabled": row["enabled"], "archived": row["archived"]}


def _stored(body: CustomIn) -> tuple:
    """Check the parts against each other and return the stored values."""
    if TRIGGERS[body.trigger.type] != body.feature:
        raise ApiError(422, "trigger_feature", "This trigger does not belong to the feature")
    if body.trigger.type == "score_below" and body.trigger.value is None:
        raise ApiError(422, "missing_value", "Give the score the audit must be below")
    if body.trigger.type == "failed_question" and not body.trigger.question_ids:
        raise ApiError(422, "missing_questions", "Choose at least one question")
    if body.trigger.type == "overdue_days" and body.trigger.days is None:
        raise ApiError(422, "missing_days", "Give the number of days overdue")
    for recipients in (body.recipients, body.escalation.recipients if body.escalation else None):
        if recipients is None:
            continue
        if recipients.emails:
            raise ApiError(422, "emails_not_allowed", "Choose people, roles or a level")
        if recipients.empty():
            raise ApiError(422, "no_recipients", "Choose at least one recipient")
    if body.escalation and body.feature != "actions":
        raise ApiError(422, "escalation_feature", "Only action notifications can escalate")
    escalation = (
        {
            "after_hours": body.escalation.after_hours,
            "recipients": body.escalation.recipients.stored(),
        }
        if body.escalation
        else None
    )
    return (
        body.name,
        body.feature,
        Jsonb(body.trigger.stored()),
        Jsonb(body.scope.stored()),
        Jsonb(body.recipients.stored()),
        list(dict.fromkeys(body.channels)),
        Jsonb(escalation) if escalation else None,
        body.enabled,
    )


async def _one(ctx: NotificationsContext, custom_id: str, *, lock: bool = False) -> dict:
    query = sql.SQL("SELECT {} FROM notifications.custom_notifications WHERE id = %s{}").format(
        COLUMNS, sql.SQL(" FOR UPDATE") if lock else sql.SQL("")
    )
    await ctx.cur.execute(query, (custom_id,))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Custom notification not found")
    return row


@router.get("", response_model=CustomList, response_model_by_alias=True)
async def list_custom(ctx: Context, archived: Annotated[bool, Query()] = False) -> CustomList:
    ctx.require(VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {} FROM notifications.custom_notifications WHERE archived = %s"
            " ORDER BY lower(name), id"
        ).format(COLUMNS),
        (archived,),
    )
    return CustomList(items=[_out(r) for r in await ctx.cur.fetchall()])


@router.get("/{custom_id}", response_model=CustomOut, response_model_by_alias=True)
async def get_custom(ctx: Context, custom_id: str) -> CustomOut:
    ctx.require(VIEW)
    return _out(await _one(ctx, path_id(custom_id, "Custom notification")))


@router.post("", status_code=201, response_model=CustomOut, response_model_by_alias=True)
async def create_custom(ctx: Context, body: CustomIn) -> CustomOut:
    ctx.require(CREATE)
    values = _stored(body)
    custom_id = new_id()
    await ctx.cur.execute(
        "INSERT INTO notifications.custom_notifications (tenant_id, id, name, feature, trigger,"
        " scope, recipients, channels, escalation, enabled, created_by, updated_by, created_at,"
        " updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (ctx.tenant_id, custom_id, *values, ctx.user_id, ctx.user_id, ctx.now, ctx.now),
    )
    row = await _one(ctx, custom_id)
    await log(ctx, "create", "custom_notification", custom_id, None, _summary(row))
    return _out(row)


@router.put("/{custom_id}", response_model=CustomOut, response_model_by_alias=True)
async def edit_custom(ctx: Context, custom_id: str, body: CustomEdit) -> CustomOut:
    ctx.require(EDIT)
    custom_id = path_id(custom_id, "Custom notification")
    before = await _one(ctx, custom_id, lock=True)
    if before["archived"]:
        raise ApiError(409, "archived", "Restore the notification before editing it")
    if before["version"] != body.version:
        raise ApiError(
            409, "version_conflict", "Someone saved this notification after you opened it"
        )
    values = _stored(body)
    await ctx.cur.execute(
        "UPDATE notifications.custom_notifications SET name = %s, feature = %s, trigger = %s,"
        " scope = %s, recipients = %s, channels = %s, escalation = %s, enabled = %s,"
        " version = version + 1, updated_by = %s, updated_at = %s WHERE id = %s",
        (*values, ctx.user_id, ctx.now, custom_id),
    )
    row = await _one(ctx, custom_id)
    await log(ctx, "update", "custom_notification", custom_id, _summary(before), _summary(row))
    return _out(row)


async def _set_archived(ctx: NotificationsContext, custom_id: str, archived: bool) -> dict:
    ctx.require(ARCHIVE)
    custom_id = path_id(custom_id, "Custom notification")
    before = await _one(ctx, custom_id, lock=True)
    if before["archived"] == archived:
        return before
    await ctx.cur.execute(
        "UPDATE notifications.custom_notifications SET archived = %s, version = version + 1,"
        " updated_by = %s, updated_at = %s WHERE id = %s",
        (archived, ctx.user_id, ctx.now, custom_id),
    )
    row = await _one(ctx, custom_id)
    action = "archive" if archived else "restore"
    await log(ctx, action, "custom_notification", custom_id, _summary(before), _summary(row))
    return row


@router.post("/{custom_id}/archive", response_model=CustomOut, response_model_by_alias=True)
async def archive_custom(ctx: Context, custom_id: str) -> CustomOut:
    return _out(await _set_archived(ctx, custom_id, True))


@router.post("/{custom_id}/restore", response_model=CustomOut, response_model_by_alias=True)
async def restore_custom(ctx: Context, custom_id: str) -> CustomOut:
    return _out(await _set_archived(ctx, custom_id, False))
