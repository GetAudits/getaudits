"""Conventions every public API (`/v1`) route shares (feature 011 T3; FR-011-06 to 10; plan A4,
A7 to A9).

- `create_public_app` builds a service's public app: base path `/v1`, the GetAudits error shape,
  the pool and the grant verifier on `app.state`. It never mounts the product routes, and the
  product app never mounts public routers (plan A4).
- `key_grant` is the dependency for the grant the gateway authorizer minted for an API key;
  `require_action` refuses a key without the permission a route needs.
- `CursorParams` and `CursorPage` are cursor paging (plan A8): newest first, `limit` up to 200,
  `nextCursor` while more rows remain. A cursor is URL-safe base64 of (sort value, id); it holds
  no secret, so it is not signed, and a malformed one answers 400 `invalid_cursor`.
- `Idempotency` stores the first answer to a create for 24 hours in the owning service's
  `<schema>.idempotency_records` (plan A7): the same key and body return that answer and change
  nothing; the same key with another body answers 409 `idempotency_key_reused`.
- `PublicModel` and `PublicInput` are the base models: camel case names, separate from the
  product models so internal changes never break v1 (plan A9). Inputs refuse unknown fields, so
  a misspelt field is an error, not silently ignored.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_shared.access_grant import HEADER, GrantClaims, GrantVerifier, grants_action
from getaudits_shared.errors import ApiError, install_error_handlers
from getaudits_shared.timeutil import utc_now

BASE_PATH = "/v1"
MAX_LIMIT = 200
DEFAULT_LIMIT = 50
IDEMPOTENCY_HEADER = "Idempotency-Key"
IDEMPOTENCY_HOURS = 24
_IDEMPOTENCY_KEY = re.compile(r"^[\x21-\x7e]{1,255}$")
_SCHEMA = re.compile(r"^[a-z_]+$")


class PublicModel(BaseModel):
    """A public answer: camel case names on the wire."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class PublicInput(BaseModel):
    """A public request body: camel case names, unknown fields refused."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


# Grants


def key_grant(request: Request) -> GrantClaims:
    """FastAPI dependency: the API key's grant, which the gateway authorizer passed on."""
    token = request.headers.get(HEADER, "").strip()
    if not token:
        raise ApiError(401, "missing_grant", "Access grant required")
    verifier: GrantVerifier = request.app.state.grant_verifier
    return verifier.verify_api_key(token)


KeyGrant = Annotated[GrantClaims, Depends(key_grant)]


def require_action(grant: GrantClaims, feature: str, action: str) -> None:
    """403 unless the key's permissions include `action` on `feature`."""
    if not grants_action(grant, feature, action):
        raise ApiError(403, "forbidden", "This API key does not have the permission for this")


# Cursor paging


def encode_cursor(sort_value: str, row_id: str) -> str:
    raw = json.dumps([sort_value, row_id], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[str, str]:
    """(sort value, id) from a cursor this module made; 400 `invalid_cursor` otherwise."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        value = None
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(part, str) and part for part in value)
    ):
        raise ApiError(400, "invalid_cursor", "The cursor is not valid; start again without one")
    return value[0], value[1]


@dataclass(frozen=True)
class CursorParams:
    limit: int
    after: tuple[str, str] | None

    @property
    def fetch(self) -> int:
        """Rows to read: one more than the page, to know whether another page follows."""
        return self.limit + 1


def cursor_params(
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(max_length=1000)] = None,
) -> CursorParams:
    """FastAPI dependency: `limit` and `cursor` query parameters (FR-011-08)."""
    return CursorParams(limit, decode_cursor(cursor) if cursor else None)


Cursor = Annotated[CursorParams, Depends(cursor_params)]


class CursorPage[T](PublicModel):
    items: list[T]
    next_cursor: str | None = None

    @classmethod
    def build(
        cls,
        rows: Sequence[Any],
        params: CursorParams,
        item: Callable[[Any], T],
        sort_value: Callable[[Any], str],
        row_id: Callable[[Any], str],
    ) -> CursorPage[T]:
        """A page from up to `params.fetch` rows read in order: the extra row only says that
        more follow, and the cursor points after the last row shown."""
        shown = list(rows[: params.limit])
        more = len(rows) > params.limit and bool(shown)
        next_cursor = encode_cursor(sort_value(shown[-1]), row_id(shown[-1])) if more else None
        return cls(items=[item(row) for row in shown], next_cursor=next_cursor)


# Idempotency


def idempotency_table_sql(schema: str) -> str:
    """The migration SQL for a service's idempotency table (plan A7), with forced row-level
    security like every tenant table. `schema` is the service's own schema name."""
    if not _SCHEMA.match(schema):
        raise ValueError("schema must be lower case letters and underscores")
    return f"""
CREATE TABLE {schema}.idempotency_records (
    tenant_id char(32) NOT NULL,
    key_id char(32) NOT NULL,
    idempotency_key varchar(255) NOT NULL,
    request_hash char(64) NOT NULL,
    status smallint NOT NULL,
    response jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, key_id, idempotency_key)
);
CREATE INDEX idempotency_records_expiry ON {schema}.idempotency_records (tenant_id, expires_at);
ALTER TABLE {schema}.idempotency_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE {schema}.idempotency_records FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {schema}.idempotency_records
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
"""


def request_hash(method: str, path: str, body: bytes) -> str:
    """SHA-256 of method, path and body. A JSON body is hashed in a canonical form, so the same
    request sent with other spacing or key order counts as the same."""
    try:
        canonical = json.dumps(
            json.loads(body), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    except ValueError:
        canonical = body
    digest = hashlib.sha256()
    for part in (method.upper().encode(), path.encode(), canonical):
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return digest.hexdigest()


@dataclass(frozen=True)
class Stored:
    status: int
    body: Any

    def response(self) -> JSONResponse:
        return JSONResponse(status_code=self.status, content=self.body)


@dataclass(frozen=True)
class Idempotency:
    """One create's idempotency key, checked inside the route's tenant transaction.

    Use: `stored = await idem.begin(cur, now)`; when it is not None, return `stored.response()`;
    otherwise do the work and call `await idem.finish(cur, now, status, body)` before the
    transaction commits. `begin` takes a transaction lock on the key, so a second request with
    the same key waits for the first to commit and then sees its answer.
    """

    schema: str
    key_id: str
    key: str | None
    hash: str

    async def begin(self, cur: AsyncCursor, now: datetime) -> Stored | None:
        if self.key is None:
            return None
        await cur.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"{self.schema}:{self.key_id}:{self.key}",),
        )
        await cur.execute(
            sql.SQL(
                "SELECT request_hash, status, response FROM {}.idempotency_records"
                " WHERE tenant_id = current_setting('app.tenant_id') AND key_id = %s"
                " AND idempotency_key = %s AND expires_at > %s"
            ).format(sql.Identifier(self.schema)),
            (self.key_id, self.key, now),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        row = _as_dict(cur, row)
        if row["request_hash"] != self.hash:
            raise ApiError(
                409,
                "idempotency_key_reused",
                "This Idempotency-Key was used for a different request in the last 24 hours",
            )
        return Stored(row["status"], row["response"])

    async def finish(self, cur: AsyncCursor, now: datetime, status: int, body: Any) -> None:
        if self.key is None:
            return
        # An expired record with the same key is replaced: the key is free again after 24 hours.
        await cur.execute(
            sql.SQL(
                "INSERT INTO {}.idempotency_records (tenant_id, key_id, idempotency_key,"
                " request_hash, status, response, created_at, expires_at)"
                " VALUES (current_setting('app.tenant_id'), %s, %s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (tenant_id, key_id, idempotency_key) DO UPDATE SET"
                " request_hash = EXCLUDED.request_hash, status = EXCLUDED.status,"
                " response = EXCLUDED.response, created_at = EXCLUDED.created_at,"
                " expires_at = EXCLUDED.expires_at"
            ).format(sql.Identifier(self.schema)),
            (
                self.key_id,
                self.key,
                self.hash,
                status,
                Jsonb(body),
                now,
                now + timedelta(hours=IDEMPOTENCY_HOURS),
            ),
        )


def _as_dict(cur: AsyncCursor, row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        return row
    names = [column.name for column in cur.description or ()]
    return dict(zip(names, row, strict=True))


def idempotency_for(schema: str) -> Callable[..., Any]:
    """A FastAPI dependency for one service's creates: reads the `Idempotency-Key` header and
    hashes the request (FR-011-09)."""
    if not _SCHEMA.match(schema):
        raise ValueError("schema must be lower case letters and underscores")

    async def dependency(request: Request, grant: KeyGrant) -> Idempotency:
        key = request.headers.get(IDEMPOTENCY_HEADER)
        if key is not None and not _IDEMPOTENCY_KEY.match(key):
            raise ApiError(
                400,
                "invalid_idempotency_key",
                "Idempotency-Key must be 1 to 255 visible characters",
            )
        body = await request.body()
        return Idempotency(
            schema, grant.sub, key, request_hash(request.method, request.url.path, body)
        )

    return dependency


async def sweep_idempotency(cur: AsyncCursor, schema: str, now: datetime) -> int:
    """Delete the tenant's expired records (run by the service's daily sweeper)."""
    await cur.execute(
        sql.SQL(
            "DELETE FROM {}.idempotency_records"
            " WHERE tenant_id = current_setting('app.tenant_id') AND expires_at <= %s"
        ).format(sql.Identifier(schema)),
        (now,),
    )
    return cur.rowcount


# The app


def create_public_app(
    name: str,
    routers: Sequence[APIRouter],
    *,
    grant_verifier: GrantVerifier | None,
    pool: AsyncConnectionPool | None,
    clock: Callable[[], datetime] = utc_now,
    **state: Any,
) -> FastAPI:
    """A service's public app under `/v1`. The app opens and closes the pool it is given; extra
    keyword arguments go on `app.state` (for example a blob store or a platform transport)."""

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
        title=f"GetAudits public API: {name}",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        # The merged reference is built from `app.openapi()` (plan A12), not served here.
        openapi_url=None,
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.state.pool = pool
    app.state.clock = clock
    app.state.grant_verifier = grant_verifier
    for key, value in state.items():
        setattr(app.state, key, value)
    for router in routers:
        app.include_router(router, prefix=BASE_PATH)
    return app
