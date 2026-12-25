"""Actions service app (feature 006 T5; ADR-002, ADR-005; plan A5, A11).

All routes sit under `/api/actions`. Signed-in routes take the Cognito token and the platform's
access grant for this service; the third-party routes (T11) use their own session instead.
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
from getaudits_shared.mail import EmailTransport, transport_from_env
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_actions.access import VIEW, actions_context
from getaudits_actions.platform import Transport, transport_for
from getaudits_actions.routes import (
    abilities,
    actions,
    assignee_rules,
    checklist_uses,
    configurations,
    evidence,
    extensions,
    lifecycle,
    public,
    schedules,
)
from getaudits_actions.routes import list as list_routes
from getaudits_actions.settings import ActionsSettings

API_PREFIX = "/api/actions"
SERVICE = "actions"


class MeOut(BaseModel):
    """Who called, as the access grant says."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: str
    user_name: str
    tenant_id: str


def blob_store_for(settings: ActionsSettings) -> BlobStore | None:
    """The S3 bucket in AWS; a local folder only when one is configured and no bucket is."""
    if settings.action_files_bucket:
        return S3BlobStore(settings.action_files_bucket)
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
    platform: Transport | None = None,
    mail: EmailTransport | None = None,
    third_party_secret: bytes | None = None,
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
        title="GetAudits actions service",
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
    # Tests pass a fixed clock so due dates and overdue checks are predictable.
    app.state.clock = clock
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    if grant_verifier is None and isinstance(settings, ActionsSettings):
        grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
    if blob_store is None and isinstance(settings, ActionsSettings):
        blob_store = blob_store_for(settings)
    app.state.blobs = blob_store
    # Third-party codes (plan A12): sent by email from here, hashed with this secret.
    if mail is None and isinstance(settings, ActionsSettings):
        mail = transport_from_env()
    app.state.mail = mail
    if third_party_secret is None and isinstance(settings, ActionsSettings):
        secret = settings.third_party_secret
        third_party_secret = secret.encode() if secret else None
    app.state.third_party_secret = third_party_secret
    if platform is None and isinstance(settings, ActionsSettings):
        platform = transport_for(settings.platform_function, settings.platform_invoke_url)
    # Places, people and custom fields for raising (plan A3).
    app.state.platform = platform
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

    # The list routes first: `/actions/filters` must win over `/actions/{action_id}`.
    router.include_router(list_routes.router)
    router.include_router(actions.router)
    router.include_router(lifecycle.router)
    router.include_router(abilities.router)
    router.include_router(evidence.router)
    router.include_router(extensions.router)
    router.include_router(public.router)
    router.include_router(configurations.router)
    router.include_router(assignee_rules.router)
    router.include_router(checklist_uses.router)
    router.include_router(schedules.router)
    router.include_router(saved_views.make_router("actions", ("actions",), actions_context, VIEW))
    if isinstance(blob_store, LocalBlobStore):
        router.include_router(local_router)
    app.include_router(router)
    return app
