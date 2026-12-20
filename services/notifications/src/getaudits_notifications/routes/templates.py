"""Email templates (006 T23; FR-006-32; BR-006-06).

Listing makes the two default templates the first time a tenant asks, so every tenant starts
with them and may edit them like any other. Reading needs `notification_setting:portal:view`;
creating `...:create`; editing `...:edit` with the version the editor read (409
`version_conflict` when someone saved in between); archiving and restoring `...:archive`. A
template that an active distribution rule uses cannot be archived. Every change writes the
activity log. Nothing is deleted.
"""

from datetime import datetime
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Query
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from getaudits_notifications.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    VIEW,
    Context,
    NotificationsContext,
    path_id,
)
from getaudits_notifications.templates import (
    DEFAULTS,
    PLACEHOLDERS,
    SAMPLE,
    render,
    unknown_placeholders,
)

router = APIRouter(prefix="/templates", tags=["email templates"])

COLUMNS = sql.SQL("id, name, subject, body, default_key, archived, version, created_at, updated_at")
DUPLICATE = "Another active template has this name"


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(min_length=1, max_length=10000)]


class TemplateIn(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: Name
    subject: Subject
    body: Body


class TemplateEdit(TemplateIn):
    version: int = Field(ge=1)


class TemplateOut(_Camel):
    id: str
    name: str
    subject: str
    body: str
    default_key: Literal["completion", "critical"] | None
    archived: bool
    version: int
    created_at: datetime
    updated_at: datetime


class TemplateList(_Camel):
    items: list[TemplateOut]


class Placeholder(_Camel):
    key: str
    label: str


class PlaceholderList(_Camel):
    items: list[Placeholder]


class PreviewIn(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    subject: Subject
    body: Body


class PreviewOut(_Camel):
    """The template filled with invented sample values, as an email would carry it."""

    subject: str
    text: str
    html: str


def _check(subject: str, body: str) -> None:
    unknown = unknown_placeholders(subject, body)
    if unknown:
        raise ApiError(
            422,
            "unknown_placeholder",
            "Use only the listed placeholders: " + ", ".join(unknown),
            {"unknown": unknown},
        )


async def ensure_defaults(ctx: NotificationsContext) -> None:
    """Make the two default templates once per tenant (FR-006-32)."""
    for d in DEFAULTS:
        await ctx.cur.execute(
            "INSERT INTO notifications.templates"
            " (tenant_id, id, name, subject, body, default_key)"
            " SELECT %s, %s, %s, %s, %s, %s"
            " WHERE NOT EXISTS (SELECT 1 FROM notifications.templates"
            "  WHERE default_key = %s)"
            " AND NOT EXISTS (SELECT 1 FROM notifications.templates"
            "  WHERE lower(name) = lower(%s) AND NOT archived)"
            " ON CONFLICT DO NOTHING",
            (ctx.tenant_id, new_id(), d.name, d.subject, d.body, d.key, d.key, d.name),
        )


async def _one(ctx: NotificationsContext, template_id: str, *, lock: bool = False) -> dict:
    query = sql.SQL("SELECT {} FROM notifications.templates WHERE id = %s{}").format(
        COLUMNS, sql.SQL(" FOR UPDATE") if lock else sql.SQL("")
    )
    await ctx.cur.execute(query, (template_id,))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Template not found")
    return row


async def _name_taken(ctx: NotificationsContext, name: str, but: str | None = None) -> bool:
    await ctx.cur.execute(
        "SELECT 1 FROM notifications.templates"
        " WHERE lower(name) = lower(%s) AND NOT archived AND id IS DISTINCT FROM %s",
        (name, but),
    )
    return await ctx.cur.fetchone() is not None


async def _log(
    ctx: NotificationsContext, action: str, entity_id: str, before: dict | None, after: dict
) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        user_name=ctx.grant.user_name or "",
        action=action,
        entity_type="email_template",
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="notifications",
    )


def _summary(row: dict) -> dict:
    return {
        "name": row["name"],
        "subject": row["subject"],
        "body": row["body"],
        "archived": row["archived"],
        "version": row["version"],
    }


@router.get("", response_model=TemplateList, response_model_by_alias=True)
async def list_templates(ctx: Context, archived: Annotated[bool, Query()] = False) -> TemplateList:
    """Active templates, or the archived ones; the defaults are made on first use."""
    ctx.require(VIEW)
    await ensure_defaults(ctx)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {} FROM notifications.templates WHERE archived = %s ORDER BY lower(name), id"
        ).format(COLUMNS),
        (archived,),
    )
    return TemplateList(items=[TemplateOut.model_validate(r) for r in await ctx.cur.fetchall()])


@router.get("/placeholders", response_model=PlaceholderList, response_model_by_alias=True)
async def placeholders(ctx: Context) -> PlaceholderList:
    ctx.require(VIEW)
    return PlaceholderList(items=[Placeholder(key=k, label=v) for k, v in PLACEHOLDERS.items()])


@router.post("/preview", response_model=PreviewOut, response_model_by_alias=True)
async def preview(ctx: Context, body: PreviewIn) -> PreviewOut:
    """The draft filled with invented sample values; nothing is saved or sent."""
    ctx.require(VIEW)
    _check(body.subject, body.body)
    out = render(body.subject, body.body, SAMPLE)
    return PreviewOut(subject=out.subject, text=out.text, html=out.html)


@router.get("/{template_id}", response_model=TemplateOut, response_model_by_alias=True)
async def get_template(ctx: Context, template_id: str) -> TemplateOut:
    ctx.require(VIEW)
    return TemplateOut.model_validate(await _one(ctx, path_id(template_id, "Template")))


@router.post("", status_code=201, response_model=TemplateOut, response_model_by_alias=True)
async def create_template(ctx: Context, body: TemplateIn) -> TemplateOut:
    ctx.require(CREATE)
    _check(body.subject, body.body)
    if await _name_taken(ctx, body.name):
        raise ApiError(409, "duplicate_name", DUPLICATE)
    template_id = new_id()
    try:
        await ctx.cur.execute(
            "INSERT INTO notifications.templates"
            " (tenant_id, id, name, subject, body, created_by, updated_by, created_at, updated_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                ctx.tenant_id,
                template_id,
                body.name,
                body.subject,
                body.body,
                ctx.user_id,
                ctx.user_id,
                ctx.now,
                ctx.now,
            ),
        )
    except psycopg.errors.UniqueViolation as exc:  # a concurrent create took the name
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    row = await _one(ctx, template_id)
    await _log(ctx, "create", template_id, None, _summary(row))
    return TemplateOut.model_validate(row)


@router.put("/{template_id}", response_model=TemplateOut, response_model_by_alias=True)
async def edit_template(ctx: Context, template_id: str, body: TemplateEdit) -> TemplateOut:
    ctx.require(EDIT)
    template_id = path_id(template_id, "Template")
    _check(body.subject, body.body)
    before = await _one(ctx, template_id, lock=True)
    if before["archived"]:
        raise ApiError(409, "archived", "Restore the template before editing it")
    if before["version"] != body.version:
        raise ApiError(409, "version_conflict", "Someone saved this template after you opened it")
    if await _name_taken(ctx, body.name, template_id):
        raise ApiError(409, "duplicate_name", DUPLICATE)
    await ctx.cur.execute(
        "UPDATE notifications.templates SET name = %s, subject = %s, body = %s,"
        " version = version + 1, updated_by = %s, updated_at = %s WHERE id = %s",
        (body.name, body.subject, body.body, ctx.user_id, ctx.now, template_id),
    )
    row = await _one(ctx, template_id)
    await _log(ctx, "update", template_id, _summary(before), _summary(row))
    return TemplateOut.model_validate(row)


async def _set_archived(ctx: NotificationsContext, template_id: str, archived: bool) -> dict:
    ctx.require(ARCHIVE)
    template_id = path_id(template_id, "Template")
    before = await _one(ctx, template_id, lock=True)
    if before["archived"] == archived:
        return before
    if archived:
        await ctx.cur.execute(
            "SELECT 1 FROM notifications.distribution_rules"
            " WHERE template_id = %s AND active AND NOT archived LIMIT 1",
            (template_id,),
        )
        if await ctx.cur.fetchone() is not None:
            raise ApiError(409, "template_in_use", "An active distribution rule uses this template")
    elif await _name_taken(ctx, before["name"], template_id):
        raise ApiError(409, "duplicate_name", DUPLICATE)
    await ctx.cur.execute(
        "UPDATE notifications.templates SET archived = %s, version = version + 1,"
        " updated_by = %s, updated_at = %s WHERE id = %s",
        (archived, ctx.user_id, ctx.now, template_id),
    )
    row = await _one(ctx, template_id)
    await _log(
        ctx, "archive" if archived else "restore", template_id, _summary(before), _summary(row)
    )
    return row


@router.post("/{template_id}/archive", response_model=TemplateOut, response_model_by_alias=True)
async def archive_template(ctx: Context, template_id: str) -> TemplateOut:
    return TemplateOut.model_validate(await _set_archived(ctx, template_id, True))


@router.post("/{template_id}/restore", response_model=TemplateOut, response_model_by_alias=True)
async def restore_template(ctx: Context, template_id: str) -> TemplateOut:
    return TemplateOut.model_validate(await _set_archived(ctx, template_id, False))
