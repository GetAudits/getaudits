"""Platform public API app, `/v1/locations`, `/v1/users`, `/v1/departments` (feature 011 T4, T5;
plan A4). A separate function from the product app: the gateway's `/v1` routes reach only this one.

The grants it checks are the platform's own (the authorizer signs them with the platform's
signer), so the verifier reads the signer's public key once instead of fetching a key set.

    uvicorn getaudits_platform.public_main:app   settings from the environment
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import cache
from typing import Any

from fastapi import FastAPI
from getaudits_shared.access_grant import GrantVerifier, Signer, jwks_of
from getaudits_shared.db import make_pool
from getaudits_shared.public_api import create_public_app
from getaudits_shared.settings import BaseServiceSettings
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool

from getaudits_platform.identity import IdentityProvider
from getaudits_platform.routes.public import departments, locations, reference, users
from getaudits_platform.settings import grant_signer_from, identity_from

SERVICE = "platform"


def verifier_for(signer: Signer | None) -> GrantVerifier | None:
    if signer is None:
        return None

    @cache
    def key_set() -> dict[str, Any]:
        return jwks_of(signer)

    return GrantVerifier(SERVICE, jwks_fetcher=key_set)


def create_platform_public_app(
    settings: BaseServiceSettings | None = None,
    *,
    pool: AsyncConnectionPool | None = None,
    signer: Signer | None = None,
    clock: Callable[[], datetime] = utc_now,
    identity: IdentityProvider | None = None,
) -> FastAPI:
    """`identity` sends invitations and disables archived users' sign-in (users, T5)."""
    if pool is None and settings is not None:
        pool = make_pool(settings)
    if signer is None:
        signer = grant_signer_from(settings)
    return create_public_app(
        SERVICE,
        [locations.router, users.router, departments.router, reference.router],
        grant_verifier=verifier_for(signer),
        pool=pool,
        clock=clock,
        identity=identity if identity is not None else identity_from(settings),
    )
