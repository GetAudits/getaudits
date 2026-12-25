"""Reports service app (feature 006 T18; ADR-002, ADR-005; plan A14).

All routes sit under `/api/reports` and take the Cognito token and the platform's access grant
for this service. T19 adds the report of a submitted audit, read from the audits and platform
internal functions (plan A3, A4); the PDF, settings and summaries follow in T20 to T21.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from getaudits_shared.access_grant import GrantClaims, GrantVerifier, current_grant
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.blobs import BlobStore, LocalBlobStore
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.local_files import local_router
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_reports.internal import Transport, transport_for
from getaudits_reports.make import FilesSettings, store_for
from getaudits_reports.routes import logos, reports, summary
from getaudits_reports.routes import settings as report_settings
from getaudits_reports.settings import ReportsSettings

API_PREFIX = "/api/reports"
SERVICE = "reports"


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
    platform: Transport | None = None,
    blob_store: BlobStore | None = None,
    link_key: bytes | None = None,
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
        title="GetAudits reports service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    # Signed report links open from an email, not from a page of the site.
    install_edge_guard(app, API_PREFIX, site_free_paths=(f"{API_PREFIX}/files/",))
    app.state.settings = settings
    app.state.pool = pool
    app.state.clock = clock
    if isinstance(settings, ReportsSettings):
        if audits is None:
            audits = transport_for(settings.audits_function, settings.audits_invoke_url)
        if platform is None:
            platform = transport_for(settings.platform_function, settings.platform_invoke_url)
    # The audits read (answers, version, files) and the platform's place (address), plan A3, A4.
    app.state.audits = audits
    app.state.platform = platform
    # Report PDFs and logos, and the key that signs 7-day report links (plan A16, A17).
    if isinstance(settings, ReportsSettings):
        files = FilesSettings()
        if blob_store is None:
            blob_store = store_for(files)
        if link_key is None and files.report_link_key:
            link_key = files.report_link_key.encode()
    app.state.blobs = blob_store
    app.state.link_key = link_key
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if grant_verifier is None and isinstance(settings, ReportsSettings):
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

    router.include_router(reports.router)
    router.include_router(reports.public)
    router.include_router(report_settings.router)
    router.include_router(logos.router)
    router.include_router(summary.router)
    if isinstance(blob_store, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
