"""Media service app (feature 009 T8; ADR-002, ADR-005; plan A1, A7).

All routes sit under `/api/media` and take the Cognito token and the platform's access grant for
this service. T8 serves the gallery; T9 adds media reports.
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

from getaudits_media.files import FilesSettings, store_for
from getaudits_media.owners import Owners, transport_for
from getaudits_media.routes import gallery, reports
from getaudits_media.settings import MediaSettings

API_PREFIX = "/api/media"
SERVICE = "media"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def owners_from(settings: MediaSettings) -> Owners:
    return Owners(
        {
            "audits": transport_for(settings.audits_function, settings.audits_invoke_url),
            "actions": transport_for(settings.actions_function, settings.actions_invoke_url),
        }
    )


def create_app(
    settings: BaseServiceSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
    grant_verifier: GrantVerifier | None = None,
    pool: AsyncConnectionPool | None = None,
    clock: Callable[[], datetime] = utc_now,
    owners: Owners | None = None,
    files: BlobStore | None = None,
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
        title="GetAudits media service",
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
    if isinstance(settings, MediaSettings):
        if grant_verifier is None:
            grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
        if owners is None:
            owners = owners_from(settings)
        if files is None:
            files = store_for(
                FilesSettings(
                    media_files_bucket=settings.media_files_bucket,
                    local_blobs_dir=settings.local_blobs_dir,
                    local_blobs_secret=settings.local_blobs_secret,
                )
            )
    app.state.owners = owners or Owners({})
    app.state.files = files
    # The shared local files router serves `app.state.blobs` (report PDFs on this machine).
    app.state.blobs = files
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

    router.include_router(gallery.router)
    router.include_router(reports.router)
    if isinstance(files, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
