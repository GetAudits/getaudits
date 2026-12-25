"""Workflows service app (feature 009 T2; ADR-002, ADR-005; plan A1 to A6).

All routes sit under `/api/workflows` and take the Cognito token and the platform's access grant
for this service. T2 serves workflow set up; T3 adds approvals, their decisions, signatures and
the pending list.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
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

from getaudits_workflows.internal import Platform, transport_for
from getaudits_workflows.routes import approvals, checklist_uses, workflows
from getaudits_workflows.settings import WorkflowsSettings

API_PREFIX = "/api/workflows"
SERVICE = "workflows"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def _blob_store(settings: WorkflowsSettings) -> BlobStore | None:
    """The S3 bucket in AWS; a local folder only when one is configured and no bucket is."""
    if settings.workflow_files_bucket:
        return S3BlobStore(settings.workflow_files_bucket)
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
    platform: Platform | None = None,
    blob_store: BlobStore | None = None,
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
        title="GetAudits workflows service",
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
    if grant_verifier is None and isinstance(settings, WorkflowsSettings):
        grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
    if isinstance(settings, WorkflowsSettings):
        if platform is None:
            platform = Platform(
                transport_for(settings.platform_function, settings.platform_invoke_url)
            )
        if blob_store is None:
            blob_store = _blob_store(settings)
    app.state.platform = platform or Platform(None)
    app.state.blobs = blob_store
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

    router.include_router(workflows.router)
    router.include_router(checklist_uses.router)
    router.include_router(approvals.router)
    if isinstance(blob_store, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
