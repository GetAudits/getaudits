"""Audits service app factory (feature 005). All routes sit under /api/audits.

Every route except health checks the Cognito access token and then the access grant the platform
signs (ADR-005): the service never reads another service's schema. Data lives in the `audits`
schema, always inside `getaudits_shared.db.tenant_transaction`.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from getaudits_shared import saved_views
from getaudits_shared.access_grant import GrantClaims, GrantVerifier, current_grant
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.local_files import local_router
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_audits import governance
from getaudits_audits.access import VIEW, audits_context
from getaudits_audits.routes import attachments as attachment_routes
from getaudits_audits.routes import audits as audits_routes
from getaudits_audits.routes import checklist_uses
from getaudits_audits.routes import lifecycle as lifecycle_routes
from getaudits_audits.routes import people as people_routes
from getaudits_audits.settings import AuditsSettings

API_PREFIX = "/api/audits"
SERVICE = "audits"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def _blob_store(settings: AuditsSettings) -> BlobStore | None:
    """The S3 bucket in AWS; a local folder only when one is configured and no bucket is."""
    if settings.audit_files_bucket:
        return S3BlobStore(settings.audit_files_bucket)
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
    blob_store: BlobStore | None = None,
    platform: governance.Transport | None = None,
    forms: governance.Transport | None = None,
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
        title="GetAudits audits service",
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
    # Tests pass a fixed clock so start dates and report times are predictable.
    app.state.clock = clock
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if grant_verifier is None and isinstance(settings, AuditsSettings):
        grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
    if blob_store is None and isinstance(settings, AuditsSettings):
        blob_store = _blob_store(settings)
    app.state.blobs = blob_store
    # 009 T15: governance rules come from the platform's internal function (plan A10).
    if platform is None and isinstance(settings, AuditsSettings):
        platform = governance.transport_for(
            settings.platform_function, settings.platform_invoke_url
        )
    app.state.platform = platform
    # 019 T3: question picture links come from the forms internal function (plan A4).
    if forms is None and isinstance(settings, AuditsSettings):
        forms = governance.transport_for(settings.forms_function, settings.forms_invoke_url)
    app.state.forms = forms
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

    # The list routes first: `/audits/filters` must win over `/audits/{audit_id}`.
    router.include_router(lifecycle_routes.router)
    router.include_router(audits_routes.router)
    router.include_router(attachment_routes.router)
    router.include_router(people_routes.router)
    router.include_router(checklist_uses.router)
    router.include_router(saved_views.make_router("audits", ("audits",), audits_context, VIEW))
    if isinstance(blob_store, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
