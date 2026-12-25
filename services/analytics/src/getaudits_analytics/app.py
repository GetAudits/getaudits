"""Analytics service app (feature 007 T7; ADR-002, ADR-005; plan A1).

All routes sit under `/api/analytics` and take the Cognito token and the platform's access grant
for this service. The fact copies are filled by the consumer (T8); the pages' APIs follow in T9
to T14 and read the internal functions of audits, actions, schedules and the platform.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from getaudits_shared.access_grant import GrantClaims, GrantVerifier, current_grant
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_analytics.internal import Transport, transport_for
from getaudits_analytics.routes import (
    actions as action_plan,
)
from getaudits_analytics.routes import (
    brief,
    dashboard,
    export,
    home,
    incidents,
    insights,
    layout,
    management,
    options,
    performance,
    search,
    summary,
    trends,
)
from getaudits_analytics.routes import (
    health as health_routes,
)
from getaudits_analytics.routes import (
    settings as settings_routes,
)
from getaudits_analytics.settings import AnalyticsSettings

API_PREFIX = "/api/analytics"
SERVICE = "analytics"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def create_app(
    settings: BaseServiceSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
    grant_verifier: GrantVerifier | None = None,
    pool: AsyncConnectionPool | None = None,
    clock: Callable[[], datetime] = utc_now,
    audits: Transport | None = None,
    actions: Transport | None = None,
    schedules: Transport | None = None,
    platform: Transport | None = None,
    forms: Transport | None = None,
) -> FastAPI:
    """Build the app. Without a pool, one is made from settings; the app opens and closes it."""
    if pool is None and settings is not None:
        pool = make_pool(settings)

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
        title="GetAudits analytics service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    install_edge_guard(app, API_PREFIX)
    app.state.settings = settings
    app.state.pool = pool
    app.state.clock = clock
    if isinstance(settings, AnalyticsSettings):
        audits = audits or transport_for(settings.audits_function, settings.audits_invoke_url)
        actions = actions or transport_for(settings.actions_function, settings.actions_invoke_url)
        schedules = schedules or transport_for(
            settings.schedules_function, settings.schedules_invoke_url
        )
        platform = platform or transport_for(
            settings.platform_function, settings.platform_invoke_url
        )
        forms = forms or transport_for(settings.forms_function, settings.forms_invoke_url)
    app.state.audits = audits
    app.state.actions = actions
    app.state.schedules = schedules
    app.state.platform = platform
    app.state.forms = forms
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if grant_verifier is None and isinstance(settings, AnalyticsSettings):
        grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
    app.state.token_verifier = token_verifier
    app.state.grant_verifier = grant_verifier

    router = APIRouter(prefix=API_PREFIX)

    @router.get("/health", summary="Liveness check, no auth and no database")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get(
        "/me",
        response_model=MeOut,
        response_model_by_alias=True,
        summary="The caller, as the access grant names them",
    )
    def me(grant: Annotated[GrantClaims, Depends(current_grant)]) -> MeOut:
        return MeOut(user_id=grant.user_id, user_name=grant.user_name, tenant_id=grant.tenant_id)

    router.include_router(home.router)
    router.include_router(brief.router)
    router.include_router(layout.router)
    router.include_router(dashboard.router)
    router.include_router(summary.router)
    router.include_router(trends.router)
    router.include_router(performance.router)
    router.include_router(action_plan.router)
    router.include_router(incidents.router)
    router.include_router(search.router)
    router.include_router(export.router)
    router.include_router(insights.router)
    router.include_router(options.router)
    router.include_router(settings_routes.router)
    router.include_router(management.router)
    router.include_router(health_routes.router)
    app.include_router(router)
    return app
