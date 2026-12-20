"""Actions public API app, `/v1/actions` (feature 011 T8; plan A4). A separate function from the
product app: the gateway's `/v1/actions` routes reach only this one.

    uvicorn getaudits_actions.public_main:app   settings from the environment
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI
from getaudits_shared.access_grant import GrantVerifier
from getaudits_shared.db import make_pool
from getaudits_shared.public_api import create_public_app
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool

from getaudits_actions.platform import Transport, transport_for
from getaudits_actions.routes.api_v1 import actions
from getaudits_actions.settings import ActionsSettings

SERVICE = "actions"


def create_actions_public_app(
    settings: BaseServiceSettings | None = None,
    *,
    pool: AsyncConnectionPool | None = None,
    grant_verifier: GrantVerifier | None = None,
    clock: Callable[[], datetime] = utc_now,
    platform: Transport | None = None,
) -> FastAPI:
    if pool is None and settings is not None:
        pool = make_pool(settings)
    if isinstance(settings, ActionsSettings):
        if grant_verifier is None:
            grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
        if platform is None:
            platform = transport_for(settings.platform_function, settings.platform_invoke_url)
    return create_public_app(
        SERVICE,
        [actions.router],
        grant_verifier=grant_verifier,
        pool=pool,
        clock=clock,
        platform=platform,
    )
