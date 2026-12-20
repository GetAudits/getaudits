"""Audits public API app, `/v1/audits` (feature 011 T6; plan A4). A separate function from the
product app: the gateway's `/v1/audits` routes reach only this one.

    uvicorn getaudits_audits.public_main:app   settings from the environment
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

from getaudits_audits.routes.public import audits
from getaudits_audits.settings import AuditsSettings

SERVICE = "audits"


def create_audits_public_app(
    settings: BaseServiceSettings | None = None,
    *,
    pool: AsyncConnectionPool | None = None,
    grant_verifier: GrantVerifier | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> FastAPI:
    if pool is None and settings is not None:
        pool = make_pool(settings)
    if grant_verifier is None and isinstance(settings, AuditsSettings):
        grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
    return create_public_app(
        SERVICE, [audits.router], grant_verifier=grant_verifier, pool=pool, clock=clock
    )
