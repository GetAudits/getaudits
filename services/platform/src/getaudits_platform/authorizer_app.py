"""Platform authorizer function (feature 011 T2; plan A5).

API Gateway invokes it for every public API request; the Lambda Web Adapter posts the event to
`/events` and returns the JSON answer to the gateway. Database access is as `platform_app`.

    uvicorn getaudits_platform.authorizer_main:app   settings from the environment
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from getaudits_shared.access_grant import Signer
from getaudits_shared.db import make_pool
from psycopg_pool import AsyncConnectionPool

from getaudits_platform.authorizer import authorize, deny
from getaudits_platform.settings import PlatformSettings, grant_signer_from


def create_authorizer_app(
    settings: PlatformSettings | None = None,
    *,
    pool: AsyncConnectionPool | None = None,
    signer: Signer | None = None,
) -> FastAPI:
    if pool is None and settings is not None:
        pool = make_pool(settings)
    if signer is None:
        signer = grant_signer_from(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if pool is not None:
            await pool.open()
        try:
            yield
        finally:
            if pool is not None:
                await pool.close()

    app = FastAPI(
        title="GetAudits platform authorizer",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def events(request: Request) -> dict[str, Any]:
        event = await request.json()
        if not isinstance(event, dict):
            return deny("", "invalid_event")
        if pool is None or signer is None:
            # Misconfigured: refuse every key rather than let requests through.
            return deny(str(event.get("methodArn", "")), "authorizer_unavailable")
        return await authorize(event, pool=pool, signer=signer)

    return app
