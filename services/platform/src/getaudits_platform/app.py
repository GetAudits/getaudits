"""Platform service app factory. All routes sit under /api/platform (plan A14)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from getaudits_shared.access_grant import Signer
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.db import make_pool
from getaudits_shared.edge import install_edge_guard
from getaudits_shared.errors import install_error_handlers
from getaudits_shared.mail import EmailTransport, transport_from_env
from getaudits_shared.settings import BaseServiceSettings
from psycopg_pool import AsyncConnectionPool

from getaudits_platform.api_keys import GatewayKeys
from getaudits_platform.identity import IdentityProvider
from getaudits_platform.routes import (
    action_picks,
    api_keys,
    associations,
    audit_picks,
    audit_trail,
    bulk,
    catalogue,
    checklist_picks,
    companies,
    custom_fields,
    departments,
    get_started,
    governance,
    grants,
    help,
    hierarchy,
    locations,
    me,
    my_sign_in,
    notification_picks,
    password_reset,
    policies,
    preview,
    pricing,
    roles,
    schedule_picks,
    second_step,
    sessions,
    sign_in,
    staff,
    tags,
    users,
    workflow_picks,
)
from getaudits_platform.routes import billing as billing_routes
from getaudits_platform.routes import sign_up as sign_up_routes
from getaudits_platform.settings import (
    BillingSetup,
    PlatformSettings,
    billing_from,
    gateway_keys_from,
    grant_signer_from,
    identity_from,
    sign_in_limits_from,
    sign_up_from,
    sms_from,
)
from getaudits_platform.sign_up import SignUpConfig
from getaudits_platform.sms import SmsSender

API_PREFIX = "/api/platform"


def create_app(
    settings: BaseServiceSettings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
    pool: AsyncConnectionPool | None = None,
    identity: IdentityProvider | None = None,
    grant_signer: Signer | None = None,
    gateway_keys: GatewayKeys | None = None,
    billing: BillingSetup | None = None,
    mail: EmailTransport | None = None,
    support_email: str | None = None,
    sms: SmsSender | None = None,
    sign_up: SignUpConfig | None = None,
    staff_tenant: str | None = None,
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
        title="GetAudits platform service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    install_edge_guard(
        app,
        API_PREFIX,
        # The other services fetch these public keys straight from this one.
        open_paths=(f"{API_PREFIX}/access-keys.json",),
        # Razorpay signs what it sends; it is not a page of the site.
        site_free_paths=(f"{API_PREFIX}/billing/webhook",),
    )
    app.state.settings = settings
    app.state.pool = pool
    app.state.identity = identity if identity is not None else identity_from(settings)
    app.state.grant_signer = (
        grant_signer if grant_signer is not None else grant_signer_from(settings)
    )
    app.state.gateway_keys = (
        gateway_keys if gateway_keys is not None else gateway_keys_from(settings)
    )
    # 009 T18: Razorpay and the plan catalogue; email for Contact support (008 plan A5).
    app.state.billing = billing if billing is not None else billing_from(settings)
    # 009 T29: text messages for mobile codes; None when SMS is not set up.
    app.state.sms = sms if sms is not None else sms_from(settings)
    # 021: sign-up limits and the trial's length.
    app.state.sign_up = sign_up if sign_up is not None else sign_up_from(settings)
    # 026: failed sign-ins by address.
    app.state.sign_in_limits = sign_in_limits_from(settings)
    # 034: the least time asking for a password link takes, account or not.
    app.state.reset_seconds = 1.5
    app.state.mail = mail if mail is not None else (transport_from_env() if settings else None)
    app.state.support_email = support_email or (
        settings.support_email if isinstance(settings, PlatformSettings) else None
    )
    # 027: the code of GetAudits' own organisation, whose people may be staff; the site's address.
    ours = settings if isinstance(settings, PlatformSettings) else None
    app.state.staff_tenant = staff_tenant or (ours.staff_tenant if ours else "")
    app.state.public_origin = ours.public_origin if ours else ""
    if token_verifier is None and settings is not None:
        token_verifier = TokenVerifier(
            settings.cognito_issuer, settings.cognito_client_id, settings.jwks_url
        )
    app.state.token_verifier = token_verifier

    router = APIRouter(prefix=API_PREFIX)

    @router.get("/health", summary="Liveness check, no auth and no database")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    router.include_router(me.router)
    router.include_router(sign_in.router)
    router.include_router(password_reset.router)
    router.include_router(sign_up_routes.router)
    router.include_router(my_sign_in.router)
    router.include_router(get_started.router)
    router.include_router(billing_routes.router)
    router.include_router(help.router)
    router.include_router(sessions.router)
    router.include_router(second_step.router)
    router.include_router(staff.router)
    router.include_router(pricing.router)
    router.include_router(governance.router)
    router.include_router(audit_trail.router)
    router.include_router(companies.router)
    router.include_router(locations.router)
    router.include_router(hierarchy.router)
    router.include_router(catalogue.router)
    router.include_router(users.router)
    router.include_router(bulk.router)
    router.include_router(roles.router)
    router.include_router(policies.router)
    router.include_router(preview.router)
    router.include_router(tags.router)
    router.include_router(departments.router)
    router.include_router(custom_fields.router)
    router.include_router(associations.router)
    router.include_router(api_keys.router)
    router.include_router(grants.router)
    router.include_router(schedule_picks.router)
    router.include_router(action_picks.router)
    router.include_router(audit_picks.router)
    router.include_router(notification_picks.router)
    router.include_router(checklist_picks.router)
    router.include_router(workflow_picks.router)
    app.include_router(router)
    return app
