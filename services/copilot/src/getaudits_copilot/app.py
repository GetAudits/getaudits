"""Copilot service app (feature 010 T1; ADR-002, ADR-005; plan A3, A10).

All routes sit under `/api/copilot` and take the Cognito token and the platform's access grant
for this service. T1 serves health and `/me`; T2 the AI status and settings; T4 Create with AI;
T6 Convert document; T7 Copilot answers; T8 conversations; T12 AI insights.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI
from getaudits_shared.access_grant import GrantClaims, GrantVerifier, current_grant
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.internal import HttpInvokeTransport, InvokeTransport
from getaudits_shared.local_files import local_router
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_copilot.model import ModelClient, client_for
from getaudits_copilot.routes import chat as chat_routes
from getaudits_copilot.routes import conversations as conversation_routes
from getaudits_copilot.routes import conversions as conversion_routes
from getaudits_copilot.routes import drafts as draft_routes
from getaudits_copilot.routes import insights as insight_routes
from getaudits_copilot.routes import settings as settings_routes
from getaudits_copilot.settings import DEFAULT_MONTHLY_TOKENS, CopilotSettings

API_PREFIX = "/api/copilot"
SERVICE = "copilot"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def analytics_for(settings: CopilotSettings):
    """The analytics internal function (AWS), its local app, or none (figures unavailable)."""
    if settings.analytics_function:
        return InvokeTransport(settings.analytics_function)
    if settings.analytics_invoke_url:
        return HttpInvokeTransport(settings.analytics_invoke_url)
    return None


def blob_store_for(settings: CopilotSettings) -> BlobStore | None:
    """The uploads bucket in AWS; a local folder only when one is set and no bucket is."""
    if settings.uploads_bucket:
        return S3BlobStore(settings.uploads_bucket)
    if settings.local_blobs_dir and settings.local_blobs_secret:
        return LocalBlobStore(
            settings.local_blobs_dir, settings.local_blobs_secret.encode(), prefix=API_PREFIX
        )
    return None


def create_app(
    settings: BaseServiceSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
    grant_verifier: GrantVerifier | None = None,
    pool: AsyncConnectionPool | None = None,
    clock: Callable[[], datetime] = utc_now,
    model: ModelClient | None = None,
    monthly_tokens: int | None = None,
    ai_region: str | None = None,
    blob_store: BlobStore | None = None,
    analytics: Any = None,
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
        title="GetAudits copilot service",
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
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if isinstance(settings, CopilotSettings):
        if grant_verifier is None:
            grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
        if model is None:
            model = client_for(
                settings.ai_backend,
                model=settings.ai_model,
                region=settings.model_region(),
                script_file=settings.ai_script_file,
            )
        if monthly_tokens is None:
            monthly_tokens = settings.ai_monthly_tokens
        if ai_region is None:
            ai_region = settings.model_region()
        if blob_store is None:
            blob_store = blob_store_for(settings)
        if analytics is None:
            analytics = analytics_for(settings)
    app.state.blobs = blob_store
    app.state.analytics = analytics
    app.state.model = model
    # 0 is a real allowance (no model calls); only a missing value takes the default.
    app.state.monthly_tokens = DEFAULT_MONTHLY_TOKENS if monthly_tokens is None else monthly_tokens
    # Shown in the AI notice; deployment configuration, never a literal (plan A2).
    app.state.ai_region = ai_region or "not set"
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

    router.include_router(settings_routes.router)
    router.include_router(draft_routes.router)
    router.include_router(conversion_routes.router)
    router.include_router(chat_routes.router)
    router.include_router(conversation_routes.router)
    router.include_router(insight_routes.router)
    if isinstance(blob_store, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
