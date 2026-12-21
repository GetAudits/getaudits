"""Webhooks in notifications settings (009 T25; FR-009-31, FR-009-32; AC-009-09; plan A15).

Full access to notifications settings is needed: view to read webhooks and their delivery log,
create to add one, edit to change, pause, rotate the secret or send a test, archive to archive
and restore. The secret is in the answer only when a webhook is added or its secret rotated.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints, field_validator

from getaudits_notifications.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    VIEW,
    Context,
    NotificationsContext,
    path_id,
)
from getaudits_notifications.routes.common import Camel, CamelIn, log
from getaudits_notifications.webhooks import (
    ACTIVE,
    ARCHIVED,
    EVENTS,
    PAUSED,
    STATUS_NAMES,
    TEST_EVENT,
    Deliverer,
    Vault,
    hint_of,
    new_secret,
    refuse_private,
)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
ENTITY = "webhook"


class WebhookIn(CamelIn):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=9, max_length=2000)]
    events: Annotated[list[str], Field(min_length=1, max_length=50)]
    active: bool = True

    @field_validator("events")
    @classmethod
    def _known(cls, value: list[str]) -> list[str]:
        unknown = [e for e in value if e not in EVENTS]
        if unknown:
            raise ValueError(f"Unknown events: {', '.join(unknown)}")
        return list(dict.fromkeys(value))


class WebhookOut(Camel):
    id: str
    name: str
    url: str
    events: list[str]
    status: Literal["active", "paused", "archived"]
    #: Why a paused webhook is paused: a person paused it, or 20 failed tries in a row.
    paused_reason: Literal["person", "failures"] | None
    #: The last 4 characters of the secret, to tell secrets apart.
    secret_hint: str
    consecutive_failures: int
    owner_name: str
    last_attempt_at: datetime | None
    last_status_code: int | None
    created_at: datetime
    updated_at: datetime


class WebhookList(Camel):
    items: list[WebhookOut]


class WebhookCreatedOut(Camel):
    webhook: WebhookOut
    #: Shown once: store it to check the `X-GetAudits-Signature` header.
    secret: str


class SecretOut(Camel):
    secret: str
    secret_hint: str


class EventOut(Camel):
    kind: str
    label: str


class AttemptOut(Camel):
    id: str
    delivery_id: str
    event_kind: str
    event_id: str
    test: bool
    attempt: int
    at: datetime
    status_code: int | None
    duration_ms: int
    error: str | None
    ok: bool
    #: Where the delivery stands now: delivered, still to try, or given up after 24 hours.
    delivery_state: Literal["pending", "delivered", "given_up"]


SELECT = (
    "SELECT w.*, a.at AS last_attempt_at, a.status_code AS last_status_code"
    " FROM notifications.webhooks w LEFT JOIN LATERAL ("
    "  SELECT at, status_code FROM notifications.webhook_attempts x"
    "  WHERE x.tenant_id = w.tenant_id AND x.webhook_id = w.id ORDER BY at DESC, id LIMIT 1"
    " ) a ON true"
)


def webhook_out(row: dict[str, Any]) -> WebhookOut:
    return WebhookOut(
        id=row["id"],
        name=row["name"],
        url=row["url"],
        events=list(row["events"]),
        status=STATUS_NAMES[row["status"]],
        paused_reason=row["paused_reason"],
        secret_hint=row["secret_hint"],
        consecutive_failures=row["consecutive_failures"],
        owner_name=row["owner_name"],
        last_attempt_at=row["last_attempt_at"],
        last_status_code=row["last_status_code"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """What the activity log keeps: never the secret, only its hint."""
    return {
        "name": row["name"],
        "url": row["url"],
        "events": list(row["events"]),
        "status": STATUS_NAMES[row["status"]],
        "secretHint": row["secret_hint"],
    }


def _vault(request: Request) -> Vault:
    vault = request.app.state.webhook_vault
    if vault is None:
        raise ApiError(503, "webhooks_unavailable", "Webhooks are not set up here")
    return vault


def _deliverer(request: Request) -> Deliverer:
    return Deliverer(_vault(request), request.app.state.webhook_transport, None)


async def _one(ctx: NotificationsContext, webhook_id: str, *, lock: bool = False) -> dict:
    await ctx.cur.execute(
        sql.SQL("{} WHERE w.id = %s{}").format(
            sql.SQL(SELECT), sql.SQL(" FOR UPDATE OF w" if lock else "")
        ),
        (path_id(webhook_id, "Webhook"),),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Webhook not found")
    return row


async def _name_free(ctx: NotificationsContext, name: str, webhook_id: str | None) -> None:
    await ctx.cur.execute(
        "SELECT 1 FROM notifications.webhooks WHERE lower(name) = lower(%s) AND status <> %s"
        " AND id IS DISTINCT FROM %s",
        (name, ARCHIVED, webhook_id),
    )
    if await ctx.cur.fetchone():
        raise ApiError(409, "name_taken", "Another webhook has this name", {"field": "name"})


@router.get("/events", response_model=list[EventOut], response_model_by_alias=True)
async def webhook_events(ctx: Context) -> list[EventOut]:
    """The events a webhook may take."""
    ctx.require(VIEW)
    return [EventOut(kind=k, label=v) for k, v in EVENTS.items()]


@router.get("", response_model=WebhookList, response_model_by_alias=True)
async def list_webhooks(ctx: Context, archived: Annotated[bool, Query()] = False) -> WebhookList:
    ctx.require(VIEW)
    where = "w.status = %s" if archived else "w.status <> %s"
    await ctx.cur.execute(
        sql.SQL("{} WHERE {} ORDER BY lower(w.name), w.id").format(sql.SQL(SELECT), sql.SQL(where)),
        (ARCHIVED,),
    )
    return WebhookList(items=[webhook_out(r) for r in await ctx.cur.fetchall()])


@router.get("/{webhook_id}", response_model=WebhookOut, response_model_by_alias=True)
async def get_webhook(ctx: Context, webhook_id: str) -> WebhookOut:
    ctx.require(VIEW)
    return webhook_out(await _one(ctx, webhook_id))


@router.post("", status_code=201, response_model=WebhookCreatedOut, response_model_by_alias=True)
async def create_webhook(ctx: Context, body: WebhookIn, request: Request) -> WebhookCreatedOut:
    ctx.require(CREATE)
    vault = _vault(request)
    await refuse_private(body.url, request.app.state.webhook_resolver)
    await _name_free(ctx, body.name, None)
    webhook_id, secret = new_id(), new_secret()
    await ctx.cur.execute(
        "INSERT INTO notifications.webhooks (tenant_id, id, name, url, events, status,"
        " paused_reason, secret, secret_hint, owner_id, owner_name, created_at, updated_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            ctx.tenant_id,
            webhook_id,
            body.name,
            body.url,
            body.events,
            ACTIVE if body.active else PAUSED,
            None if body.active else "person",
            vault.seal(ctx.tenant_id, webhook_id, secret),
            hint_of(secret),
            ctx.user_id,
            ctx.grant.user_name or "",
            ctx.now,
            ctx.now,
        ),
    )
    row = await _one(ctx, webhook_id)
    await log(ctx, "create", ENTITY, webhook_id, None, _snapshot(row))
    return WebhookCreatedOut(webhook=webhook_out(row), secret=secret)


@router.put("/{webhook_id}", response_model=WebhookOut, response_model_by_alias=True)
async def edit_webhook(
    ctx: Context, webhook_id: str, body: WebhookIn, request: Request
) -> WebhookOut:
    ctx.require(EDIT)
    before = await _one(ctx, webhook_id, lock=True)
    if before["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore the webhook before changing it")
    await refuse_private(body.url, request.app.state.webhook_resolver)
    await _name_free(ctx, body.name, before["id"])
    was_active = before["status"] == ACTIVE
    await ctx.cur.execute(
        "UPDATE notifications.webhooks SET name = %s, url = %s, events = %s, status = %s,"
        " paused_reason = %s, consecutive_failures = %s, revision = revision + 1,"
        " updated_at = %s WHERE id = %s",
        (
            body.name,
            body.url,
            body.events,
            ACTIVE if body.active else PAUSED,
            None if body.active else (before["paused_reason"] if not was_active else "person"),
            0 if body.active and not was_active else before["consecutive_failures"],
            ctx.now,
            before["id"],
        ),
    )
    if body.active and not was_active:
        # Resumed: deliveries still inside their 24 hours are tried again now.
        await ctx.cur.execute(
            "UPDATE notifications.webhook_deliveries SET next_attempt_at = %s"
            " WHERE webhook_id = %s AND state = 'pending'",
            (ctx.now, before["id"]),
        )
    row = await _one(ctx, webhook_id)
    if _snapshot(row) != _snapshot(before):
        await log(ctx, "update", ENTITY, before["id"], _snapshot(before), _snapshot(row))
    return webhook_out(row)


@router.post("/{webhook_id}/rotate-secret", response_model=SecretOut, response_model_by_alias=True)
async def rotate_secret(ctx: Context, webhook_id: str, request: Request) -> SecretOut:
    """A new secret, shown once; the old one stops signing at once."""
    ctx.require(EDIT)
    vault = _vault(request)
    before = await _one(ctx, webhook_id, lock=True)
    if before["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore the webhook before changing it")
    secret = new_secret()
    await ctx.cur.execute(
        "UPDATE notifications.webhooks SET secret = %s, secret_hint = %s,"
        " revision = revision + 1, updated_at = %s WHERE id = %s",
        (vault.seal(ctx.tenant_id, before["id"], secret), hint_of(secret), ctx.now, before["id"]),
    )
    row = await _one(ctx, webhook_id)
    await log(ctx, "rotate_secret", ENTITY, before["id"], _snapshot(before), _snapshot(row))
    return SecretOut(secret=secret, secret_hint=hint_of(secret))


async def _set_archived(ctx: NotificationsContext, webhook_id: str, archived: bool) -> WebhookOut:
    ctx.require(ARCHIVE)
    before = await _one(ctx, webhook_id, lock=True)
    if (before["status"] == ARCHIVED) != archived:
        if not archived:
            await _name_free(ctx, before["name"], before["id"])
        # A restored webhook comes back paused, to be resumed on purpose.
        await ctx.cur.execute(
            "UPDATE notifications.webhooks SET status = %s, paused_reason = %s,"
            " revision = revision + 1, updated_at = %s WHERE id = %s",
            (
                ARCHIVED if archived else PAUSED,
                None if archived else "person",
                ctx.now,
                before["id"],
            ),
        )
        row = await _one(ctx, webhook_id)
        await log(
            ctx,
            "archive" if archived else "restore",
            ENTITY,
            before["id"],
            _snapshot(before),
            _snapshot(row),
        )
        return webhook_out(row)
    return webhook_out(before)


@router.post("/{webhook_id}/archive", response_model=WebhookOut, response_model_by_alias=True)
async def archive_webhook(ctx: Context, webhook_id: str) -> WebhookOut:
    return await _set_archived(ctx, webhook_id, True)


@router.post("/{webhook_id}/restore", response_model=WebhookOut, response_model_by_alias=True)
async def restore_webhook(ctx: Context, webhook_id: str) -> WebhookOut:
    return await _set_archived(ctx, webhook_id, False)


@router.post("/{webhook_id}/test", response_model=AttemptOut, response_model_by_alias=True)
async def send_test(ctx: Context, webhook_id: str, request: Request) -> AttemptOut:
    """Sends a `webhook.test` event now and answers with the try; a test is never retried and
    does not count towards pausing the webhook."""
    ctx.require(EDIT)
    deliverer = _deliverer(request)
    webhook = await _one(ctx, webhook_id)
    if webhook["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore the webhook before testing it")
    delivery_id, event_id = new_id(), new_id()
    payload = {
        "id": event_id,
        "type": TEST_EVENT,
        "createdAt": ctx.now.isoformat(),
        "data": {"webhookId": webhook["id"], "webhookName": webhook["name"]},
    }
    await ctx.cur.execute(
        "INSERT INTO notifications.webhook_deliveries (tenant_id, id, webhook_id, event_id,"
        " event_kind, payload, test, state, next_attempt_at, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, true, 'pending', %s, %s)",
        (
            ctx.tenant_id,
            delivery_id,
            webhook["id"],
            event_id,
            TEST_EVENT,
            Jsonb(payload),
            ctx.now,
            ctx.now,
        ),
    )
    await ctx.cur.execute(
        "SELECT * FROM notifications.webhook_deliveries WHERE id = %s", (delivery_id,)
    )
    delivery = await ctx.cur.fetchone()
    await deliverer.attempt(ctx.cur, webhook, delivery, ctx.now)
    page = await _attempts(ctx, webhook["id"], PageParams(page=1, size=1), delivery_id)
    return page.items[0]


async def _attempts(
    ctx: NotificationsContext, webhook_id: str, params: PageParams, delivery_id: str | None = None
) -> Page[AttemptOut]:
    where = sql.SQL("a.webhook_id = %s") + (
        sql.SQL(" AND a.delivery_id = %s") if delivery_id else sql.SQL("")
    )
    args: list[Any] = [webhook_id, *([delivery_id] if delivery_id else [])]
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM notifications.webhook_attempts a WHERE {}").format(
            where
        ),
        args,
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT a.*, d.event_kind, d.event_id, d.test, d.state"
            " FROM notifications.webhook_attempts a JOIN notifications.webhook_deliveries d"
            " ON d.tenant_id = a.tenant_id AND d.id = a.delivery_id"
            " WHERE {} ORDER BY a.at DESC, a.attempt DESC, a.id LIMIT %s OFFSET %s"
        ).format(where),
        [*args, params.size, params.offset],
    )
    items = [
        AttemptOut(
            id=r["id"],
            delivery_id=r["delivery_id"],
            event_kind=r["event_kind"],
            event_id=r["event_id"],
            test=r["test"],
            attempt=r["attempt"],
            at=r["at"],
            status_code=r["status_code"],
            duration_ms=r["duration_ms"],
            error=r["error"],
            ok=r["status_code"] is not None and 200 <= r["status_code"] < 300,
            delivery_state=r["state"],
        )
        for r in await ctx.cur.fetchall()
    ]
    return Page[AttemptOut].build(items, total, params)


@router.get(
    "/{webhook_id}/deliveries", response_model=Page[AttemptOut], response_model_by_alias=True
)
async def delivery_log(
    ctx: Context,
    webhook_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[AttemptOut]:
    """Every try, newest first: time, event, status code, duration and attempt (FR-009-31)."""
    ctx.require(VIEW)
    webhook = await _one(ctx, webhook_id)
    return await _attempts(ctx, webhook["id"], PageParams(page=page, size=size))
