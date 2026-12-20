"""Shared pieces of the platform's public routes (feature 011 T4, T5)."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

import psycopg
from fastapi import Depends, Request
from getaudits_shared.access_grant import GrantClaims
from getaudits_shared.activity import write_activity
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.public_api import Idempotency, idempotency_for
from psycopg import AsyncCursor
from pydantic import BaseModel, ValidationError

from getaudits_platform.context import request_id_of
from getaudits_platform.schemas.public import EXTERNAL_ID_PATTERN, BatchOut, BatchRow, RowError

_EXTERNAL_ID = re.compile(EXTERNAL_ID_PATTERN)
Idem = Annotated[Idempotency, Depends(idempotency_for("platform"))]


def check_external_id(value: str) -> str:
    if not _EXTERNAL_ID.match(value):
        raise ApiError(
            422,
            "invalid_external_id",
            'An external id is 1 to 100 visible characters other than "/"',
        )
    return value


@asynccontextmanager
async def key_transaction(
    request: Request, grant: GrantClaims
) -> AsyncIterator[tuple[AsyncCursor, datetime, str]]:
    """The key's tenant transaction, the request time and the request id."""
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with tenant_transaction(pool, grant.tenant_id) as cur:
        yield cur, request.app.state.clock(), request_id_of(request)


async def lock_external_id(cur: AsyncCursor, kind: str, tenant_id: str, external_id: str) -> None:
    """Serialise writes to one external id, so two puts at once cannot both create."""
    await cur.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"platform:{kind}:{tenant_id}:{external_id}",),
    )


async def log_key_change(
    cur: AsyncCursor,
    grant: GrantClaims,
    request_id: str,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    """Activity log row with the key as the actor, "API key: <name>" (FR-011-03)."""
    await write_activity(
        cur,
        tenant_id=grant.tenant_id,
        user_id=grant.user_id,
        user_name=grant.user_name,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=request_id,
    )


def validation_row_error(exc: ValidationError) -> RowError:
    details = [
        {"loc": [str(p) for p in e["loc"]], "message": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]
    return RowError(code="validation_error", message="Row validation failed", details=details)


def raw_external_id(raw: Any) -> str | None:
    value = raw.get("externalId") if isinstance(raw, dict) else None
    return value if isinstance(value, str) and len(value) <= 100 else None


Upsert = Callable[[Any], Awaitable[tuple[str, dict[str, Any]]]]
OUTCOMES = ("created", "updated", "unchanged", "failed")


async def run_batch(
    cur: AsyncCursor,
    items: list[Any],
    model: type[BaseModel],
    upsert: Upsert,
    unique_violation: RowError,
) -> dict[str, Any]:
    """Each row validated, then written in its own savepoint, so one bad row fails alone
    (plan A10). `upsert` gets the validated row and answers (outcome, record)."""
    results: list[BatchRow] = []
    seen: set[str] = set()
    for raw in items:
        try:
            item = model.model_validate(raw)
        except ValidationError as exc:
            results.append(
                BatchRow(
                    external_id=raw_external_id(raw),
                    outcome="failed",
                    error=validation_row_error(exc),
                )
            )
            continue
        external_id: str = item.external_id  # type: ignore[attr-defined]
        if external_id in seen:
            error = RowError(
                code="duplicate_in_batch", message="This external id is already in the batch"
            )
            results.append(BatchRow(external_id=external_id, outcome="failed", error=error))
            continue
        seen.add(external_id)
        try:
            async with cur.connection.transaction():
                outcome, row = await upsert(item)
        except ApiError as exc:
            error = RowError(code=exc.code, message=exc.message, details=exc.details)
            results.append(BatchRow(external_id=external_id, outcome="failed", error=error))
            continue
        except psycopg.errors.UniqueViolation as exc:
            error = unique_row_error(exc, unique_violation)
            results.append(BatchRow(external_id=external_id, outcome="failed", error=error))
            continue
        results.append(BatchRow(external_id=external_id, outcome=outcome, id=row["id"]))
    counts = {k: sum(r.outcome == k for r in results) for k in OUTCOMES}
    return BatchOut(**counts, items=results).model_dump(mode="json", by_alias=True)


EXTERNAL_ID_TAKEN = "Another record already has this external id"


def _external_id_clash(exc: psycopg.errors.UniqueViolation) -> bool:
    return (exc.diag.constraint_name or "").endswith("_external_id_unique")


def unique_row_error(exc: psycopg.errors.UniqueViolation, fallback: RowError) -> RowError:
    """Which unique rule a write broke: the external id, or the record's own (code, name or
    email). Writes to one external id take its lock, so the first is a rare race."""
    if _external_id_clash(exc):
        return RowError(code="external_id_taken", message=EXTERNAL_ID_TAKEN)
    return fallback


def unique_api_error(exc: psycopg.errors.UniqueViolation, fallback: ApiError) -> ApiError:
    if _external_id_clash(exc):
        return ApiError(409, "external_id_taken", EXTERNAL_ID_TAKEN)
    return fallback
