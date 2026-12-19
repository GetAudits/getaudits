"""Consumer: apply events from the queue once each (005 plan A4; ADR-002 rule 2).

In AWS an SQS event source invokes the consuming service's consumer function; the Lambda Web
Adapter posts the batch to /events and the answer's `batchItemFailures` tells SQS which messages
to deliver again (a message that keeps failing lands in the dead-letter queue). Locally the relay
posts the same shape.

Each event is applied in its own tenant transaction: the event id goes into `<schema>.inbox`
first, and a repeat does nothing, so redelivery never applies an event twice. The handler runs in
the same transaction, so a failure leaves no trace and the event is retried.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

from getaudits_shared.db import make_pool, tenant_transaction
from getaudits_shared.events import Event
from getaudits_shared.outbox import _names

log = logging.getLogger("getaudits_shared.consumer")
Handler = Callable[[AsyncCursor, Event], Awaitable[None]]
OPEN_TIMEOUT_SECONDS = 20.0


def parse_body(body: str) -> Event:
    """An event from an SQS message body: the raw event, or an SNS notification holding it."""
    raw = json.loads(body)
    if isinstance(raw, dict) and raw.get("Type") == "Notification" and "Message" in raw:
        raw = json.loads(raw["Message"])
    return Event.model_validate(raw)


async def apply_once(
    pool: AsyncConnectionPool, schema: str, handler: Handler, event: Event
) -> bool:
    """Apply one event in its tenant's transaction; False when it was applied before."""
    async with tenant_transaction(pool, event.tenant_id) as cur:
        await cur.execute(
            f"INSERT INTO {schema}.inbox (tenant_id, event_id, kind, received_at)"  # noqa: S608
            " VALUES (%s, %s, %s, now()) ON CONFLICT DO NOTHING RETURNING event_id",
            (event.tenant_id, event.id, event.kind),
        )
        if await cur.fetchone() is None:
            return False
        await handler(cur, event)
        return True


async def handle_records(
    pool: AsyncConnectionPool,
    schema: str,
    handlers: Mapping[str, Handler],
    records: Sequence[Mapping[str, Any]],
) -> list[str]:
    """Apply a batch; returns the message ids to deliver again."""
    _names(schema, "x", "x")
    failed: list[str] = []
    for record in records:
        message_id = str(record.get("messageId", ""))
        try:
            event = parse_body(str(record.get("body", "")))
        except Exception:
            log.exception("unreadable message %s", message_id)
            failed.append(message_id)
            continue
        handler = handlers.get(event.kind)
        if handler is None:
            continue  # not for this service: the subscription filter normally keeps it away
        try:
            await apply_once(pool, schema, handler, event)
        except Exception:
            log.exception("event %s (%s) failed", event.id, event.kind)
            failed.append(message_id)
    return failed


def create_consumer_app(
    schema: str,
    handlers: Mapping[str, Handler],
    *,
    database_url: str | None = None,
    pool_factory: Callable[[str], AsyncConnectionPool] | None = None,
    open_timeout: float = OPEN_TIMEOUT_SECONDS,
) -> FastAPI:
    """The consumer function's app: POST /events takes an SQS batch.

    The connection's user is the service's app role (the proxy secret in AWS); tests pass a
    `pool_factory` of their own.
    """
    url = database_url if database_url is not None else os.environ.get("GETAUDITS_DATABASE_URL", "")
    factory = pool_factory or (lambda u: make_pool(conninfo=u, min_size=1, max_size=2))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = factory(url)
        await pool.open(wait=True, timeout=open_timeout)
        app.state.pool = pool
        try:
            yield
        finally:
            await pool.close()

    app = FastAPI(
        title=f"GetAudits {schema} consumer", docs_url=None, redoc_url=None, lifespan=lifespan
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def consume(request: Request) -> dict[str, list[dict[str, str]]]:
        body = await request.json()
        records = body.get("Records", []) if isinstance(body, dict) else []
        failed = await handle_records(request.app.state.pool, schema, handlers, records)
        return {"batchItemFailures": [{"itemIdentifier": m} for m in failed]}

    return app
