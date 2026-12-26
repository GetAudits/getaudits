"""Joining service app (feature 033 T2; ADR-002, ADR-005, ADR-007).

All routes sit under `/api/joining`. Those in `routes/public.py` need no sign-in: they serve the
page behind an invitation's link. The rest take the Cognito token and the platform's access grant
for this service.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import APIRouter, FastAPI
from getaudits_shared.access_grant import GrantVerifier
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.mail import transport_from_env
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool

from getaudits_joining.access import Tools
from getaudits_joining.links import Links
from getaudits_joining.platform import Platform, transport_for
from getaudits_joining.routes import invitations, public, staff
from getaudits_joining.settings import JoiningSettings

API_PREFIX = "/api/joining"
SERVICE = "joining"


def create_app(
    settings: JoiningSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
    grant_verifier: GrantVerifier | None = None,
    pool: AsyncConnectionPool | None = None,
    clock: Callable[[], datetime] = utc_now,
    platform: Platform | None = None,
    tools: Tools | None = None,
) -> FastAPI:
    """Build the app. Without a pool, one is made from settings; the app opens and closes it."""
    if settings is not None:
        pool = pool or make_pool(settings)
        token_verifier = token_verifier or TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
        grant_verifier = grant_verifier or GrantVerifier(SERVICE, settings.access_jwks_url)
        platform = platform or Platform(
            transport_for(settings.platform_function, settings.platform_invoke_url)
        )
        tools = tools or Tools(
            Links(settings.joining_link_key, settings.public_origin), transport_from_env()
        )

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
        title="GetAudits joining service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    install_edge_guard(app, API_PREFIX)
    app.state.pool = pool
    app.state.clock = clock
    app.state.platform = platform or Platform(None)
    app.state.tools = tools
    app.state.token_verifier = token_verifier
    app.state.grant_verifier = grant_verifier

    router = APIRouter(prefix=API_PREFIX)

    @router.get("/health", summary="Liveness check, no auth and no database")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    router.include_router(public.router)
    router.include_router(invitations.router)
    router.include_router(staff.router)
    app.include_router(router)
    return app
