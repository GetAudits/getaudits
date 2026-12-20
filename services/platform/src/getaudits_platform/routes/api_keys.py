"""Public API keys: list, create, rotate, revoke (feature 011 T1; FR-011-01 to 05; plan A1, A6).

Configuration full access manages keys: view lists them, create makes one, edit rotates and
archive revokes. The secret is returned once by create and rotate; only its hash is stored.
Rotation keeps the old secret working for 24 hours; revoking stops the key at once. Every change
writes the activity log without any secret or hash. A tenant has at most 20 active keys.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Request, Response
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id

from getaudits_platform.access import require_action
from getaudits_platform.api_keys import (
    LIMITS,
    MAX_ACTIVE_KEYS,
    MAX_EXPIRY_DAYS,
    ROTATION_GRACE_HOURS,
    GatewayKeys,
    NoGatewayKeys,
    new_key,
)
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.public_reference import reference_bytes
from getaudits_platform.schemas.api_keys import (
    ApiKeyIn,
    ApiKeyLimits,
    ApiKeyList,
    ApiKeyOut,
    ApiKeySecretOut,
)

router = APIRouter(tags=["api keys"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
FEATURE = "feat:api_keys"
log = logging.getLogger(__name__)

_COLUMNS = (
    "k.id, k.name, k.prefix, k.permissions, k.company_ids, k.location_ids, k.created_at,"
    " k.last_used_at, k.expires_at, k.revoked_at, k.previous_until, k.gateway_key_id,"
    " u.name AS created_by_name"
)
_SELECT = (
    f"SELECT {_COLUMNS} FROM platform.api_keys k"  # noqa: S608 (fixed column list, no input)
    " JOIN platform.users u ON u.tenant_id = k.tenant_id AND u.id = k.created_by"
)


def _gateway(request: Request) -> GatewayKeys:
    return getattr(request.app.state, "gateway_keys", None) or NoGatewayKeys()


def _status(row: dict[str, Any], now: datetime) -> str:
    if row["revoked_at"] is not None:
        return "revoked"
    if row["expires_at"] is not None and row["expires_at"] <= now:
        return "expired"
    return "active"


def _out(row: dict[str, Any], now: datetime) -> ApiKeyOut:
    grace = row["previous_until"]
    return ApiKeyOut(
        id=row["id"],
        name=row["name"],
        prefix=row["prefix"],
        permissions=list(row["permissions"]),
        company_ids=list(row["company_ids"]),
        location_ids=list(row["location_ids"]),
        status=_status(row, now),
        created_at=row["created_at"],
        created_by_name=row["created_by_name"],
        last_used_at=row["last_used_at"],
        expires_at=row["expires_at"],
        revoked_at=row["revoked_at"],
        previous_secret_until=grace if grace is not None and grace > now else None,
    )


def _logged(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the activity log keeps: no secret, no hash, no gateway id."""
    if row is None:
        return None
    keep = ("name", "prefix", "permissions", "company_ids", "location_ids", "expires_at")
    out = {k: row[k] for k in keep if k in row}
    for k in ("expires_at", "revoked_at", "previous_until"):
        if row.get(k) is not None:
            out[k] = row[k].isoformat()
    return {k: (list(v) if isinstance(v, list | tuple) else v) for k, v in out.items()}


async def _log(ctx: RequestContext, action: str, key_id: str, before, after) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="api_key",
        entity_id=key_id,
        before=_logged(before),
        after=_logged(after),
        request_id=ctx.request_id,
    )


async def _load(ctx: RequestContext, key_id: str, *, lock: bool = False) -> dict[str, Any]:
    query = _SELECT + " WHERE k.id = %s"
    await ctx.cur.execute(query + (" FOR UPDATE OF k" if lock else ""), (key_id,))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "API key not found")
    return row


async def _check_scope(ctx: RequestContext, body: ApiKeyIn) -> None:
    for table, ids, label in (
        ("companies", body.company_ids, "company"),
        ("locations", body.location_ids, "location"),
    ):
        wanted = sorted(set(ids))
        if not wanted:
            continue
        await ctx.cur.execute(
            f"SELECT id FROM platform.{table} WHERE id = ANY(%s)",  # noqa: S608 (fixed names)
            (wanted,),
        )
        found = {r["id"] for r in await ctx.cur.fetchall()}
        missing = [i for i in wanted if i not in found]
        if missing:
            raise ApiError(422, f"unknown_{label}", f"Unknown {label}", {"ids": missing})


def _check_expiry(expires_at: datetime | None, now: datetime) -> None:
    if expires_at is None:
        return
    if expires_at.tzinfo is None:
        raise ApiError(422, "invalid_expiry", "Give the expiry with a time zone")
    if expires_at <= now:
        raise ApiError(422, "invalid_expiry", "The expiry must be in the future")
    if expires_at > now + timedelta(days=MAX_EXPIRY_DAYS):
        raise ApiError(422, "invalid_expiry", "A key can last at most 2 years")


def _limits() -> ApiKeyLimits:
    return ApiKeyLimits(
        per_second=LIMITS["perSecond"],
        burst=LIMITS["burst"],
        per_day=LIMITS["perDay"],
        max_active_keys=MAX_ACTIVE_KEYS,
        best_effort=True,
    )


@router.get("/api-keys", response_model=ApiKeyList, summary="List API keys")
async def list_api_keys(request: Request, claims: ClaimsDep) -> ApiKeyList:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "api_key:portal:view")
        await ctx.cur.execute(_SELECT + " ORDER BY k.revoked_at IS NOT NULL, k.created_at DESC")
        rows = await ctx.cur.fetchall()
    now = datetime.now(UTC)
    return ApiKeyList(items=[_out(r, now) for r in rows], limits=_limits())


@router.get(
    "/api-keys/reference",
    response_class=Response,
    responses={200: {"content": {"application/json": {"schema": {"type": "object"}}}}},
    summary="The public API reference (OpenAPI 3.1)",
)
async def api_reference(request: Request, claims: ClaimsDep) -> Response:
    """The reference page and its download on the keys page (FR-011-11)."""
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "api_key:portal:view")
    return Response(reference_bytes(), media_type="application/json")


@router.post(
    "/api-keys", response_model=ApiKeySecretOut, status_code=201, summary="Create an API key"
)
async def create_api_key(request: Request, claims: ClaimsDep, body: ApiKeyIn) -> ApiKeySecretOut:
    now = datetime.now(UTC)
    _check_expiry(body.expires_at, now)
    gateway = _gateway(request)
    for attempt in range(2):
        try:
            return await _create(request, claims, body, gateway, now)
        except psycopg.errors.UniqueViolation as exc:
            constraint = exc.diag.constraint_name
            if constraint == "api_keys_active_name_unique":
                raise ApiError(409, "name_taken", "Another active key has this name") from exc
            if constraint != "api_keys_prefix_unique" or attempt == 1:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


async def _create(request, claims, body: ApiKeyIn, gateway: GatewayKeys, now) -> ApiKeySecretOut:
    key = new_key()
    key_id = new_id()
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "api_key:portal:create")
        await _check_scope(ctx, body)
        # One create at a time per tenant, so the active key limit holds.
        await ctx.cur.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 11))", (ctx.tenant_id,)
        )
        await ctx.cur.execute(
            "SELECT count(*) AS n FROM platform.api_keys"
            " WHERE revoked_at IS NULL AND (expires_at IS NULL OR expires_at > now())"
        )
        if (await ctx.cur.fetchone())["n"] >= MAX_ACTIVE_KEYS:
            raise ApiError(
                409, "key_limit_reached", f"A tenant can have {MAX_ACTIVE_KEYS} active keys"
            )
        await ctx.cur.execute(
            "INSERT INTO platform.api_keys (id, tenant_id, name, prefix, secret_hash, permissions,"
            " company_ids, location_ids, expires_at, created_by)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                key_id,
                ctx.tenant_id,
                body.name,
                key.prefix,
                key.secret_hash,
                sorted(set(body.permissions)),
                sorted(set(body.company_ids)),
                sorted(set(body.location_ids)),
                body.expires_at,
                ctx.user["id"],
            ),
        )
        try:
            gateway_id = await asyncio.to_thread(gateway.register, key_id, tenant_id=ctx.tenant_id)
        except Exception as exc:
            log.exception("could not register the key with the API gateway")
            raise ApiError(
                503, "gateway_unavailable", "Could not create the key, try again"
            ) from exc
        if gateway_id is not None:
            await ctx.cur.execute(
                "UPDATE platform.api_keys SET gateway_key_id = %s WHERE id = %s",
                (gateway_id, key_id),
            )
        row = await _load(ctx, key_id)
        await _log(ctx, "create", key_id, None, row)
    return ApiKeySecretOut(key=_out(row, now), secret=key.secret)


@router.post(
    "/api-keys/{key_id}/rotate",
    response_model=ApiKeySecretOut,
    summary="Make a new secret; the old one works for 24 hours",
)
async def rotate_api_key(request: Request, claims: ClaimsDep, key_id: str) -> ApiKeySecretOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "api_key:portal:edit")
        before = await _load(ctx, key_id, lock=True)
        now = datetime.now(UTC)
        if _status(before, now) != "active":
            raise ApiError(409, "key_not_active", "Only an active key can be rotated")
        key = new_key(before["prefix"])
        await ctx.cur.execute(
            "UPDATE platform.api_keys SET previous_hash = secret_hash,"
            " previous_until = now() + make_interval(hours => %s),"
            " secret_hash = %s, updated_at = now() WHERE id = %s",
            (ROTATION_GRACE_HOURS, key.secret_hash, key_id),
        )
        after = await _load(ctx, key_id)
        await _log(ctx, "rotate", key_id, before, after)
    return ApiKeySecretOut(key=_out(after, now), secret=key.secret)


@router.post("/api-keys/{key_id}/revoke", response_model=ApiKeyOut, summary="Revoke a key now")
async def revoke_api_key(request: Request, claims: ClaimsDep, key_id: str) -> ApiKeyOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "api_key:portal:archive")
        before = await _load(ctx, key_id, lock=True)
        if before["revoked_at"] is None:
            await ctx.cur.execute(
                "UPDATE platform.api_keys SET revoked_at = now(), revoked_by = %s,"
                " previous_hash = NULL, previous_until = NULL, updated_at = now() WHERE id = %s",
                (ctx.user["id"], key_id),
            )
            after = await _load(ctx, key_id)
            await _log(ctx, "revoke", key_id, before, after)
        else:
            after = before
    if before["revoked_at"] is None and after["gateway_key_id"]:
        # The authorizer already refuses the key; the gateway key only stops counting usage.
        try:
            await asyncio.to_thread(_gateway(request).disable, after["gateway_key_id"])
        except Exception:
            log.exception("could not disable the gateway key %s", after["gateway_key_id"])
    return _out(after, datetime.now(UTC))
