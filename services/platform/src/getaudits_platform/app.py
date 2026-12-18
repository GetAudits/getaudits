"""Platform service app factory. All routes sit under /api/platform (plan A14)."""

from fastapi import APIRouter, FastAPI
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.settings import BaseServiceSettings

API_PREFIX = "/api/platform"


def create_app(
    settings: BaseServiceSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
) -> FastAPI:
    app = FastAPI(
        title="GetAudits platform service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    install_error_handlers(app)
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

    app.include_router(router)
    return app
