"""Daily extension app for the schedules extend function (004 T15; plan A1, AWS resources).

An EventBridge rule invokes the extend function once a day. The function runs this app from the
schedules image behind the Lambda Web Adapter, which posts the event to /events. The app asks
`schedules.tenants_to_extend` which tenants have active schedules short of the 90-day horizon
(tenant ids only; migration 0004), then extends each inside that tenant's own transaction as
`schedules_app`. It is never part of the API.

    uvicorn getaudits_schedules.extend_app:app     GETAUDITS_DATABASE_URL from the environment
    uv run python -m getaudits_schedules.extend_app   the same run once, by hand
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from getaudits_shared.db import make_pool
from psycopg_pool import AsyncConnectionPool

from getaudits_schedules import generate
from getaudits_schedules.extend import run

log = logging.getLogger("getaudits_schedules.extend")
OPEN_TIMEOUT_SECONDS = 20.0


async def tenants_due(pool: AsyncConnectionPool, until: date) -> list[str]:
    """Tenants with an active schedule whose horizon is short of `until`, in id order."""
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT schedules.tenants_to_extend(%s)", (until,))
        return [row["tenants_to_extend"] for row in await cur.fetchall()]


async def extend_all(database_url: str, now: datetime, open_timeout: float) -> dict[str, int]:
    """One run of the daily job: how many tenants were visited and schedules extended."""
    pool = make_pool(conninfo=database_url, min_size=1, max_size=1)
    await pool.open(wait=True, timeout=open_timeout)
    try:
        tenants = await tenants_due(pool, generate.horizon(now))
        done = await run(pool, tenants, now)
    finally:
        await pool.close()
    return {"tenants": len(done), "schedules": sum(done.values())}


def create_extend_app(
    *,
    database_url: str | None = None,
    clock: Callable[[], datetime] | None = None,
    open_timeout: float = OPEN_TIMEOUT_SECONDS,
) -> FastAPI:
    url = database_url if database_url is not None else os.environ.get("GETAUDITS_DATABASE_URL", "")
    now = clock or (lambda: datetime.now(UTC))
    app = FastAPI(title="GetAudits schedules daily extension", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def extend_event() -> Any:
        try:
            counts = await extend_all(url, now(), open_timeout)
        except Exception:
            # Logged with the traceback in CloudWatch; the answer carries no connection details.
            log.exception("extension failed")
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "extension failed; see the function log"},
            )
        log.info("extended %s schedules in %s tenants", counts["schedules"], counts["tenants"])
        return {"status": "ok", **counts}

    return app


def main() -> None:
    url = os.environ.get("GETAUDITS_DATABASE_URL", "")
    if not url:
        raise SystemExit("GETAUDITS_DATABASE_URL is not set")
    counts = asyncio.run(
        extend_all(url, datetime.now(UTC), OPEN_TIMEOUT_SECONDS),
        loop_factory=asyncio.SelectorEventLoop,
    )
    print(json.dumps(counts))


app = create_extend_app()

if __name__ == "__main__":
    main()
