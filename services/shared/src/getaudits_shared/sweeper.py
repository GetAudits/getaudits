"""Timed sweeper functions (006 plan A13): due reminders, missed occurrences.

An EventBridge rule invokes the sweeper function on a timer; the Lambda Web Adapter posts the
event to /events. The app asks `tenants` which tenants have work (a narrow database function that
returns tenant ids only, as schedules' daily extension does), then runs `sweep` for each inside
that tenant's own transaction as the service's app role. `sweep` marks each row it handles, so a
reminder fires once however often the timer runs, and enqueues its events in the same
transaction.

A tenant that fails is logged and rolled back without stopping the others; the run then answers
500 so the function's error alarm fires, and the next run tries that tenant again.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

from getaudits_shared.db import make_pool, tenant_transaction

log = logging.getLogger("getaudits_shared.sweeper")
Tenants = Callable[[AsyncCursor, datetime], Awaitable[list[str]]]
Sweep = Callable[[AsyncCursor, datetime], Awaitable[int]]
OPEN_TIMEOUT_SECONDS = 20.0


async def sweep_all(
    pool: AsyncConnectionPool, tenants: Tenants, sweep: Sweep, now: datetime
) -> dict[str, int]:
    async with pool.connection() as conn, conn.cursor() as cur:
        tenant_ids = await tenants(cur, now)
        await conn.commit()
    items = failed = 0
    for tenant_id in tenant_ids:
        try:
            async with tenant_transaction(pool, tenant_id) as cur:
                items += await sweep(cur, now)
        except Exception:
            log.exception("sweep failed for a tenant")
            failed += 1
    return {"tenants": len(tenant_ids), "items": items, "failed": failed}


def create_sweeper_app(
    name: str,
    tenants: Tenants,
    sweep: Sweep,
    *,
    database_url: str | None = None,
    clock: Callable[[], datetime] | None = None,
    open_timeout: float = OPEN_TIMEOUT_SECONDS,
) -> FastAPI:
    url = database_url if database_url is not None else os.environ.get("GETAUDITS_DATABASE_URL", "")
    now = clock or (lambda: datetime.now(UTC))
    app = FastAPI(title=f"GetAudits {name} sweeper", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def run() -> Any:
        pool = make_pool(conninfo=url, min_size=1, max_size=1)
        try:
            await pool.open(wait=True, timeout=open_timeout)
            counts = await sweep_all(pool, tenants, sweep, now())
        except Exception:
            # Logged with the traceback; the answer carries no connection details.
            log.exception("%s sweep failed", name)
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "sweep failed; see the function log"},
            )
        finally:
            await pool.close()
        log.info("%s swept %s", name, counts)
        if counts["failed"]:
            return JSONResponse(status_code=500, content={"status": "partial", **counts})
        return {"status": "ok", **counts}

    return app
