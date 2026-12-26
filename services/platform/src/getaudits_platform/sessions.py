# ruff: noqa: S608  (constant pieces of SQL are joined here; every value is a parameter)
"""Sessions: one for each sign-in (feature 031; FR-031-01, 05, 06; plan How it works).

Every token of one sign-in carries the same `origin_jti`. The first request with it adds the
session; every later one finds it here, and an ended or too old session is refused. Module services
act only on access grants the platform issues, so they stop when the last grant runs out.
"""

import re
from collections.abc import Mapping
from typing import Any

import jwt
from getaudits_shared.auth import Claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor

# The sign-in service's own limit: a refresh token lasts 30 days.
LONGEST_HOURS = 720
# GetAudits' own staff can open every customer, so their session ends sooner (FR-033-12).
STAFF_HOURS = 12
COUNTRY_HEADER = "cloudfront-viewer-country"

# First match wins: Edge and Opera also say Chrome, and Chrome also says Safari.
_BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser/", "Samsung Internet"),
    ("Firefox/", "Firefox"),
    ("FxiOS/", "Firefox"),
    ("CriOS/", "Chrome"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("CrOS", "ChromeOS"),
    ("Macintosh", "Mac"),
    ("Linux", "Linux"),
)

# Still usable: not ended, and younger than the organisation's limit.
ACTIVE_SQL = (
    "(s.ended_at IS NULL AND s.started_at > now() - make_interval(hours => least(coalesce("
    "nullif((SELECT g.session_max_hours FROM platform.governance_settings g), 0),"
    f" {LONGEST_HOURS}), CASE WHEN EXISTS (SELECT 1 FROM platform.staff_members m"
    f" WHERE m.user_id = s.user_id AND m.status = 1) THEN {STAFF_HOURS} END)))"
)


def device_name(user_agent: str) -> str:
    """A name a person knows their device by, such as "Safari on iPhone"."""
    browser = next((name for mark, name in _BROWSERS if mark in user_agent), "")
    system = next((name for mark, name in _SYSTEMS if mark in user_agent), "")
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "Unknown device"


def _country(headers: Mapping[str, str]) -> str | None:
    value = headers.get(COUNTRY_HEADER, "")
    return value if re.fullmatch(r"[A-Z]{2}", value) else None


def signed_out() -> ApiError:
    return ApiError(401, "signed_out", "Sign in to continue")


async def _find(cur: AsyncCursor, origin_jti: str) -> dict[str, Any] | None:
    await cur.execute(
        f"SELECT s.id, s.user_id, {ACTIVE_SQL} AS active,"
        " s.last_seen_at < now() - interval '5 minutes' AS stale"
        " FROM platform.user_sessions s WHERE s.origin_jti = %s",
        (origin_jti,),
    )
    return await cur.fetchone()


async def _refuse_older_than_reset(
    cur: AsyncCursor, user_id: str, headers: Mapping[str, str]
) -> None:
    """FR-034-06: a new password ends the sessions listed here, but a sign-in from before it that
    has made no request yet is not listed. Five seconds are allowed for clocks that differ."""
    signed_in = _auth_time(headers)
    if signed_in is None:
        return
    await cur.execute(
        "SELECT 1 FROM platform.password_resets WHERE user_id = %s"
        " AND used_at > to_timestamp(%s) + interval '5 seconds' LIMIT 1",
        (user_id, signed_in),
    )
    if await cur.fetchone() is not None:
        raise signed_out()


def _auth_time(headers: Mapping[str, str]) -> int | None:
    """When the person signed in, from a token whose signature the request has already passed."""
    try:
        payload = jwt.decode(
            headers.get("authorization", "").partition(" ")[2], options={"verify_signature": False}
        )
    except jwt.PyJWTError:
        return None
    value = payload.get("auth_time")
    return value if isinstance(value, int) else None


async def check(
    cur: AsyncCursor, claims: Claims, user_id: str, headers: Mapping[str, str]
) -> str | None:
    """The id of the request's session; 401 when it has ended or is too old. None for a token
    without a session id, which only tests and the local issuer make."""
    if not claims.origin_jti:
        return None
    found = await _find(cur, claims.origin_jti)
    if found is None:
        # Two first requests can arrive together; one adds the session and both find it.
        await cur.execute(
            "INSERT INTO platform.user_sessions"
            " (id, tenant_id, user_id, origin_jti, device, country)"
            " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, origin_jti) DO NOTHING",
            (
                new_id(),
                claims.tenant_id,
                user_id,
                claims.origin_jti,
                device_name(headers.get("user-agent", "")),
                _country(headers),
            ),
        )
        # After the insert, which waits for a password reset holding the person's row, as the reset
        # waits for this. So one of the two always sees the other; a refusal undoes the insert.
        await _refuse_older_than_reset(cur, user_id, headers)
        found = await _find(cur, claims.origin_jti)
    if found is None or found["user_id"] != user_id or not found["active"]:
        raise signed_out()
    if found["stale"]:
        await cur.execute(
            "UPDATE platform.user_sessions SET last_seen_at = now(),"
            " country = coalesce(%s, country) WHERE id = %s",
            (_country(headers), found["id"]),
        )
    return found["id"]


async def usable(cur: AsyncCursor, origin_jti: str) -> bool:
    """For a renewal: False once the session has ended or is too old. A session not seen yet has
    not made its first request, so it may go on."""
    found = await _find(cur, origin_jti)
    return found is None or bool(found["active"])


def ids_in(access_token: str) -> tuple[str, str] | None:
    """The tenant and session in a token the sign-in service has just handed to the platform, so
    its signature needs no check here; None when it names neither."""
    try:
        payload = jwt.decode(access_token, options={"verify_signature": False})
    except jwt.PyJWTError:
        return None
    tenant, origin = payload.get("tenant_id"), payload.get("origin_jti")
    return (tenant, origin) if isinstance(tenant, str) and isinstance(origin, str) else None
