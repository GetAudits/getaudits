"""Notifications service app (feature 006 T23; ADR-002, ADR-005; plan A18, A19).

All routes sit under `/api/notifications` and take the Cognito token and the platform's access
grant for this service. T23 adds email templates; T24 distribution rules, system and custom
notifications (the consumer is `consumer_app.py`); T25 the person's in-app notifications,
preferences and broadcast banner, the delivery log, channels and broadcasts.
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
from getaudits_shared.mail import EmailTransport, transport_from_env
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_notifications.internal import Platform, transport_for
from getaudits_notifications.routes import (
    broadcasts,
    checklist_uses,
    custom,
    deliveries,
    rules,
    system,
    templates,
    webhooks,
)
from getaudits_notifications.routes import me as my_routes
from getaudits_notifications.settings import NotificationsSettings
from getaudits_notifications.webhooks import (
    HttpsTransport,
    Resolver,
    Transport,
    Vault,
    system_resolver,
)

API_PREFIX = "/api/notifications"
SERVICE = "notifications"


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
    mail: EmailTransport | None = None,
    platform: Platform | None = None,
    webhook_vault: Vault | None = None,
    webhook_resolver: Resolver | None = None,
    webhook_transport: Transport | None = None,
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
        title="GetAudits notifications service",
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
    # SES in AWS, a JSON-lines file locally (plan A19); None when neither is configured.
    if mail is None and isinstance(settings, NotificationsSettings):
        mail = transport_from_env()
    app.state.mail = mail
    # Broadcast audiences come from the platform's internal function (T25).
    if platform is None and isinstance(settings, NotificationsSettings):
        platform = Platform(transport_for(settings.platform_function, settings.platform_invoke_url))
    app.state.platform = platform or Platform(None)
    # Webhooks (009 T25): the secret key, and the address checks and sender for Send test.
    if webhook_vault is None and isinstance(settings, NotificationsSettings):
        webhook_vault = Vault.from_env()
    app.state.webhook_vault = webhook_vault
    app.state.webhook_resolver = webhook_resolver or system_resolver
    app.state.webhook_transport = webhook_transport or HttpsTransport(app.state.webhook_resolver)
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if grant_verifier is None and isinstance(settings, NotificationsSettings):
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

    for module in (
        templates,
        rules,
        system,
        custom,
        deliveries,
        broadcasts,
        webhooks,
        my_routes,
        checklist_uses,
    ):
        router.include_router(module.router)
    app.include_router(router)
    return app
