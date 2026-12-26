"""Stop one address from guessing passwords for many people (feature 026 T2; FR-026-06).

The sign-in provider locks one account after repeated wrong passwords. That does not stop one
address trying a common password on hundreds of accounts, so failures are also counted by address,
in the database, where every running copy of the service sees the same count. People who sign in
correctly are never counted, so a whole office behind one address is not slowed down.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import Request
from getaudits_shared.edge import visitor_address
from getaudits_shared.errors import ApiError

from getaudits_platform.sign_up import SignUpConfig, address_hash

Kind = Literal["password", "code", "address", "reset"]


@dataclass(frozen=True)
class SignInLimits:
    """How many failures one address may have in a window, for each kind of attempt."""

    password: int = 20  # wrong passwords and wrong codes
    code: int = 20  # codes asked for by text message
    address: int = 60  # organisation codes that do not exist
    reset: int = 20  # password links asked for, and links that do not work (034)
    window_seconds: int = 900


async def _add(request: Request, kind: Kind, add: int) -> int:
    pool = request.app.state.pool
    if pool is None:
        return 0
    limits: SignInLimits = request.app.state.sign_in_limits
    config: SignUpConfig = request.app.state.sign_up
    client = request.client.host if request.client else None
    key = address_hash(config.hash_key, visitor_address(request.headers, client))
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT platform.sign_in_failures_add(%s, %s, %s, %s) AS failures",
            (kind, key, add, limits.window_seconds),
        )
        row = await cur.fetchone()
    return row["failures"] if isinstance(row, dict) else row[0]


async def check(request: Request, kind: Kind) -> None:
    """429 when this address already failed too often."""
    limits: SignInLimits = request.app.state.sign_in_limits
    if await _add(request, kind, 0) >= getattr(limits, kind):
        raise ApiError(429, "sign_in_busy", "Too many attempts. Wait 15 minutes and try again.")


async def failed(request: Request, kind: Kind) -> None:
    await _add(request, kind, 1)
