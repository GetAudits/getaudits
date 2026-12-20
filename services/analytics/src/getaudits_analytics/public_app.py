"""Analytics public API app, `/v1/reporting/*` (feature 011 T7; plan A4). A separate function
from the product app: the gateway's `/v1/reporting/` routes reach only this one.

    uvicorn getaudits_analytics.public_main:app   settings from the environment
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

from getaudits_analytics.internal import Transport, transport_for
from getaudits_analytics.routes.public import reporting
from getaudits_analytics.settings import AnalyticsSettings

SERVICE = "analytics"


def create_analytics_public_app(
    settings: BaseServiceSettings | None = None,
    *,
    pool: AsyncConnectionPool | None = None,
    grant_verifier: GrantVerifier | None = None,
    clock: Callable[[], datetime] = utc_now,
    schedules: Transport | None = None,
) -> FastAPI:
    """`schedules` gives occurrence counts for schedule completion (as on 007 insights)."""
    if pool is None and settings is not None:
        pool = make_pool(settings)
    if isinstance(settings, AnalyticsSettings):
        if grant_verifier is None:
            grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
        schedules = schedules or transport_for(
            settings.schedules_function, settings.schedules_invoke_url
        )
    return create_public_app(
        SERVICE,
        [reporting.router],
        grant_verifier=grant_verifier,
        pool=pool,
        clock=clock,
        schedules=schedules,
    )
