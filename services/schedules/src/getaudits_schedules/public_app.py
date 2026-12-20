"""Schedules public API app, `/v1/schedules` and `/v1/occurrences` (feature 011 T9; plan A4).
A separate function from the product app: the gateway's routes reach only this one. It calls
the platform and audits internal functions to resolve the ids a key sends.

    uvicorn getaudits_schedules.public_main:app   settings from the environment
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol

from fastapi import FastAPI
from getaudits_shared.access_grant import GrantVerifier
from getaudits_shared.db import make_pool
from getaudits_shared.internal import HttpInvokeTransport, InvokeTransport
from getaudits_shared.public_api import create_public_app
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool

from getaudits_schedules.routes import api_v1
from getaudits_schedules.settings import SchedulesSettings

SERVICE = "schedules"


class Transport(Protocol):
    async def call(self, op: str, tenant_id: str, **args: Any) -> Any: ...


def transport_for(function_name: str | None, invoke_url: str | None) -> Transport | None:
    """The Lambda function in AWS, the local internal app on this machine, or none."""
    if function_name:
        return InvokeTransport(function_name)
    if invoke_url:
        return HttpInvokeTransport(invoke_url)
    return None


def create_schedules_public_app(
    settings: BaseServiceSettings | None = None,
    *,
    pool: AsyncConnectionPool | None = None,
    grant_verifier: GrantVerifier | None = None,
    clock: Callable[[], datetime] = utc_now,
    platform: Transport | None = None,
    audits: Transport | None = None,
) -> FastAPI:
    if pool is None and settings is not None:
        pool = make_pool(settings)
    if isinstance(settings, SchedulesSettings):
        if grant_verifier is None:
            grant_verifier = GrantVerifier(SERVICE, settings.access_jwks_url)
        if platform is None:
            platform = transport_for(settings.platform_function, settings.platform_invoke_url)
        if audits is None:
            audits = transport_for(settings.audits_function, settings.audits_invoke_url)
    return create_public_app(
        SERVICE,
        [api_v1.router],
        grant_verifier=grant_verifier,
        pool=pool,
        clock=clock,
        platform=platform,
        audits=audits,
    )
