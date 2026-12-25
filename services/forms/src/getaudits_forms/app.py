"""Forms service app factory (feature 003). All routes sit under /api/forms.

Every route except health checks the Cognito access token and then the access grant the platform
signs (ADR-005): the service never reads the platform schema. Data lives in the `forms` schema,
always inside `getaudits_shared.db.tenant_transaction`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from getaudits_shared.access_grant import GrantClaims, GrantVerifier, current_grant
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.local_files import local_router
from getaudits_shared.mail import EmailTransport, transport_from_env
from getaudits_shared.settings import BaseServiceSettings
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_forms.library_files import LIBRARY_ROOT
from getaudits_forms.library_files import library as template_library
from getaudits_forms.platform import Transport as PlatformTransport
from getaudits_forms.platform import transport_for as platform_transport_for
from getaudits_forms.routes import checklists, drafts, library, pictures, requests, templates
from getaudits_forms.settings import FormsSettings

API_PREFIX = "/api/forms"
SERVICE = "forms"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def blob_store_for(settings: FormsSettings) -> BlobStore | None:
    """The requests bucket in AWS; a local folder only when one is set and no bucket is."""
    if settings.template_requests_bucket:
        return S3BlobStore(settings.template_requests_bucket)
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
    library_root: Path = LIBRARY_ROOT,
    blob_store: BlobStore | None = None,
    mail: EmailTransport | None = None,
    support_email: str | None = None,
    platform: PlatformTransport | None = None,
) -> FastAPI:
    """Build the app. Without a pool, one is made from settings; the app opens and closes it.

    The template library is read and checked first: an invalid file stops the start (008 A1).
    """
    app_library = template_library(library_root)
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
        title="GetAudits forms service",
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
    app.state.library = app_library
    # 008 T3: request files, the support email and the address it goes to (plan A4, A5).
    if isinstance(settings, FormsSettings):
        blob_store = blob_store or blob_store_for(settings)
        mail = mail or transport_from_env()
        support_email = support_email or settings.support_email
    app.state.blobs = blob_store
    app.state.mail = mail
    app.state.support_email = support_email
    # 008 T4: get started is marked done on the platform (plan A7).
    if platform is None and isinstance(settings, FormsSettings):
        platform = platform_transport_for(settings.platform_function, settings.platform_invoke_url)
    app.state.platform = platform
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if grant_verifier is None and isinstance(settings, FormsSettings):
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

    router.include_router(checklists.router)
    router.include_router(drafts.router)
    router.include_router(pictures.router)
    router.include_router(library.router)
    router.include_router(templates.router)
    router.include_router(requests.router)
    if isinstance(blob_store, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
