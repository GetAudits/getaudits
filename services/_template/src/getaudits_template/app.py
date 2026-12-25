"""Template service app factory. All routes sit under /api/template (plan A14).

It shows what every service has from day one: one route prefix, the shared error shape, token
checks through the shared verifier, and settings from the environment. When the module gets its
first table, follow the platform service: its own schema and Alembic migrations, a forced
row-level security policy with a cross-tenant test, and all work inside
`getaudits_shared.db.tenant_transaction`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from getaudits_shared.auth import Claims, TokenVerifier, current_claims
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.settings import BaseServiceSettings
from pydantic import BaseModel, ConfigDict, Field

API_PREFIX = "/api/template"


class Caller(BaseModel):
    """Who called, as the verified token says."""

    model_config = ConfigDict(populate_by_name=True)

    sub: str
    tenant_id: str = Field(alias="tenantId")


def create_app(
    settings: BaseServiceSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
) -> FastAPI:
    """Build the app. Without a verifier, one is made from settings."""
    app = FastAPI(
        title="GetAudits template service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    install_error_handlers(app)
    install_edge_guard(app, API_PREFIX)
    app.state.settings = settings
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    app.state.token_verifier = token_verifier

    router = APIRouter(prefix=API_PREFIX)

    @router.get("/health", summary="Liveness check, no auth and no database")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get(
        "/caller",
        summary="The signed-in caller; replace with the module's first route",
        response_model_by_alias=True,
    )
    def caller(claims: Annotated[Claims, Depends(current_claims)]) -> Caller:
        return Caller(sub=claims.sub, tenant_id=claims.tenant_id)

    app.include_router(router)
    return app
