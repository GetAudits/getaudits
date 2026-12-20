"""Pieces shared by the analytics routes: the camelCase model base, rounding, sorting."""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from fastapi import Request
from getaudits_shared.errors import ApiError
from psycopg import sql
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_analytics.access import AnalyticsContext
from getaudits_analytics.filters import Filters
from getaudits_analytics.scope import audit_where, resolve_where, tagged_locations

_ID = re.compile(r"^[0-9a-f]{32}$")


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def rounded(value: Any) -> float | None:
    """A figure to 2 decimals, or None when there is nothing to average."""
    return None if value is None else round(float(value), 2)


def rate(part: int, whole: int) -> float:
    """`part` as a percentage of `whole`, 0 when `whole` is 0."""
    return round(100 * part / whole, 2) if whole else 0.0


def order_by(
    sort: str | None,
    order: str | None,
    columns: Mapping[str, str],
    default: str,
    default_order: str,
) -> sql.Composable:
    """ORDER BY for an allowed sort key (camelCase) and direction, or 422 `invalid_sort`.
    Only names from `columns` reach the SQL, as identifiers."""
    key = sort or default
    if key not in columns:
        raise ApiError(422, "invalid_sort", f"sort must be one of: {', '.join(columns)}.")
    direction = (order or default_order).lower()
    if direction not in ("asc", "desc"):
        raise ApiError(422, "invalid_sort", "order must be asc or desc.")
    return sql.SQL("{} {} NULLS LAST").format(
        sql.Identifier(columns[key]), sql.SQL(direction.upper())
    )


def one_of(value: str | None, allowed: tuple[str, ...], name: str) -> str:
    """`value` (default the first allowed) when allowed, or 422 `invalid_filter`."""
    chosen = value or allowed[0]
    if chosen not in allowed:
        raise ApiError(422, "invalid_filter", f"{name} must be one of: {', '.join(allowed)}.")
    return chosen


async def scored_where(
    ctx: AnalyticsContext, request: Request, capsules: list, filters: Filters, alias: str = "a"
) -> sql.Composable:
    """Submitted audits in the caller's scope and the filters (scores never include audits in
    progress, FR-007-05)."""
    return await resolve_where(
        ctx.cur,
        request.app.state.platform,
        ctx.tenant_id,
        capsules,
        filters,
        alias=alias,
        scores=True,
    )


async def any_status_where(
    ctx: AnalyticsContext, request: Request, capsules: list, filters: Filters, alias: str = "a"
) -> sql.Composable:
    """Audits in the caller's scope and the filters whatever their status (incidents and
    search show audits in progress with their status, whatever the volume setting)."""
    tagged = None
    if filters.location_tag_ids:
        tagged = await tagged_locations(
            request.app.state.platform, ctx.tenant_id, filters.location_tag_ids
        )
    return audit_where(capsules, filters, alias=alias, tag_location_ids=tagged, in_progress=True)


def ids_param(values: list[str] | None, name: str, limit: int = 200) -> list[str]:
    """Repeated 32-character id parameters, or 422 `invalid_filter`."""
    chosen = values or []
    if len(chosen) > limit or any(not _ID.match(v) for v in chosen):
        raise ApiError(422, "invalid_filter", f"{name} takes up to {limit} 32-character ids.")
    return chosen


def number(value: Any) -> Any:
    """Decimals from the database as floats for JSON and CSV."""
    return float(value) if isinstance(value, Decimal) else value
