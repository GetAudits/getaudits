"""Relay: publish a schema's outbox (005 plan A3; ADR-002 rule 2).

In AWS each producing service's image runs `create_relay_app` behind the Lambda Web Adapter; an
EventBridge rule posts to /events every minute and the app publishes every pending event to the
SNS topic (`SnsTransport`). Locally `tools/local-stack.py relay` runs `relay_forever` with
`HttpTransport`, which posts the same SQS-shaped batches straight to each consumer app.

Delivery is at least once: events are marked sent only after the transport accepted them, so a
crash in between sends them again, and consumers record what they have applied (`consumer`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from psycopg_pool import AsyncConnectionPool

from getaudits_shared import outbox
from getaudits_shared.db import make_pool
from getaudits_shared.events import Event, consumers_of

log = logging.getLogger("getaudits_shared.relay")
BATCH = 100
MAX_BATCHES = 50  # one invocation sends at most 5,000 events; the next run takes the rest
OPEN_TIMEOUT_SECONDS = 20.0


class Transport(Protocol):
    async def send(self, events: Sequence[Event]) -> None: ...


class SnsTransport:
    """Publish each event to one SNS topic with its kind as a message attribute."""

    def __init__(self, topic_arn: str, client: Any | None = None) -> None:
        self.topic_arn = topic_arn
        if client is None:
            import boto3  # only where AWS is used

            client = boto3.client("sns")
        self.client = client

    async def send(self, events: Sequence[Event]) -> None:
        for event in events:
            await asyncio.to_thread(
                self.client.publish,
                TopicArn=self.topic_arn,
                Message=event.model_dump_json(),
                MessageAttributes={"kind": {"DataType": "String", "StringValue": event.kind}},
            )


def _post_json(url: str, body: str) -> None:
    if not url.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise ValueError("the local relay posts only to this machine")
    request = urllib.request.Request(  # noqa: S310  (scheme and host checked above)
        url, data=body.encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
        failures = json.loads(answer.read() or b"{}").get("batchItemFailures", [])
    if failures:
        raise RuntimeError(f"{url} could not apply {len(failures)} events")


class HttpTransport:
    """Local runs: post SQS-shaped batches to each consuming service's consumer app."""

    def __init__(
        self, urls: Mapping[str, str], post: Callable[[str, str], None] = _post_json
    ) -> None:
        self.urls = dict(urls)
        self.post = post

    async def send(self, events: Sequence[Event]) -> None:
        by_service: dict[str, list[Event]] = {}
        for event in events:
            for service in consumers_of(event.kind):
                by_service.setdefault(service, []).append(event)
        for service, batch in by_service.items():
            url = self.urls.get(service)
            if url is None:
                raise RuntimeError(f"no local consumer url for {service}")
            body = json.dumps(
                {"Records": [{"messageId": e.id, "body": e.model_dump_json()} for e in batch]}
            )
            await asyncio.to_thread(self.post, url, body)


async def relay_once(pool: AsyncConnectionPool, schema: str, transport: Transport) -> int:
    """Publish pending events in batches until none are left (or MAX_BATCHES); returns the count."""
    sent = 0
    for _ in range(MAX_BATCHES):
        async with pool.connection() as conn, conn.cursor() as cur:
            events = await outbox.pending(cur, schema, BATCH)
            await conn.commit()
        if not events:
            break
        await transport.send(events)
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await outbox.mark_sent(cur, schema, [e.id for e in events])
        sent += len(events)
    return sent


def create_relay_app(
    schema: str,
    *,
    database_url: str | None = None,
    transport: Transport | None = None,
    open_timeout: float = OPEN_TIMEOUT_SECONDS,
) -> FastAPI:
    """The relay function's app: POST /events publishes everything pending."""
    url = database_url if database_url is not None else os.environ.get("GETAUDITS_DATABASE_URL", "")
    app = FastAPI(title=f"GetAudits {schema} relay", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def relay_event() -> Any:
        try:
            chosen = transport or SnsTransport(os.environ["GETAUDITS_EVENTS_TOPIC_ARN"])
            pool = make_pool(conninfo=url, min_size=1, max_size=1)
            await pool.open(wait=True, timeout=open_timeout)
            try:
                sent = await relay_once(pool, schema, chosen)
            finally:
                await pool.close()
        except Exception:
            log.exception("relay failed")
            return JSONResponse(
                status_code=500, content={"status": "failed", "error": "relay failed; see the log"}
            )
        if sent:
            log.info("relayed %s events from %s", sent, schema)
        return {"status": "ok", "sent": sent}

    return app


async def relay_forever(
    database_url: str, schemas: Sequence[str], transport: Transport, interval: float
) -> None:
    """Local loop: relay every schema, sleep, repeat; errors are logged and retried."""
    pool = make_pool(conninfo=database_url, min_size=1, max_size=1)
    await pool.open(wait=True, timeout=OPEN_TIMEOUT_SECONDS)
    try:
        while True:
            for schema in schemas:
                try:
                    await relay_once(pool, schema, transport)
                except Exception:
                    log.exception("relay of %s failed; retrying", schema)
            await asyncio.sleep(interval)
    finally:
        await pool.close()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Relay outboxes to local consumers.")
    parser.add_argument("--schema", action="append", required=True)
    parser.add_argument("--consumer", action="append", default=[], help="service=url")
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args(argv)
    url = os.environ.get("GETAUDITS_DATABASE_URL", "")
    if not url:
        raise SystemExit("GETAUDITS_DATABASE_URL is not set")
    urls = dict(item.split("=", 1) for item in args.consumer)
    logging.basicConfig(level=logging.INFO)
    asyncio.run(
        relay_forever(url, args.schema, HttpTransport(urls), args.interval),
        loop_factory=asyncio.SelectorEventLoop,
    )


if __name__ == "__main__":
    main()
