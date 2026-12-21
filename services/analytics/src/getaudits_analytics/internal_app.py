"""Analytics internal function for Copilot's read tools (feature 010 T7; FR-010-14; plan A6,
A13; research R10).

Only the copilot function may invoke it (the infrastructure names the caller); it is never part
of the API. Copilot forwards the person's access grant, issued for the copilot service; each
operation checks it (`GrantVerifier.verify_forwarded`) and answers with the same route code as
the analytics pages, under the person's own scope, so Copilot never sees a figure the person
could not see on the page.

Every operation takes `grant` (the forwarded grant) and `query` (the analytics filters as page
query parameters: `from`, `to`, `company`, `location`, `checklist`, ...):

- `audit_results`: audits grouped by `groupBy` (company, location or checklist) with a total,
  as the summary page (FR-007-11).
- `failed_questions`: the questions with the highest failure rate, at most `limit` (1 to 25), as
  the dashboard's question table (FR-007-09).
- `actions_summary`: open and overdue actions by priority, raised and closed per week, and the
  locations with most open actions, as action insights (FR-007-26); needs action access.
- `schedule_completion`: planned, on time, late, missed and skipped occurrences overall, by
  location and by checklist, as schedule insights (FR-007-27); needs schedule access.
- `list_checklists`: the companies, locations and checklists the person can filter by, with
  their ids (no people: auditors and assignees are left out, FR-010-03).
- `people_names`: the names of the auditors, assignees and people seen the person can see. Copilot
  uses them only to take names out of what it sends to the model and put them back in the answer
  (FR-010-03); they are never sent.

A refusal (no access, a bad filter, a grant for another tenant) comes back as `InternalRefusal`
with the code the page would answer.

    uvicorn getaudits_analytics.internal_app:app     settings from the environment
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from getaudits_shared.access_grant import GrantVerifier
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalRefusal, create_internal_app
from getaudits_shared.timeutil import utc_now
from psycopg import AsyncCursor

from getaudits_analytics.access import AnalyticsContext
from getaudits_analytics.filters import Filters, parse_filters, today_for
from getaudits_analytics.internal import Transport, transport_for
from getaudits_analytics.routes import dashboard, insights, options, summary

# The service the forwarded grant was issued for.
FORWARDED_BY = "copilot"
MAX_QUESTIONS = 25
_QUERY_KEYS = frozenset(
    {"from", "to", "company", "checklist", "location", "locationTag", "failedOnly"}
)


@dataclass
class Deps:
    verifier: GrantVerifier
    platform: Transport | None
    schedules: Transport | None
    clock: Callable[[], datetime] = utc_now


class _Request:
    """What the analytics route code reads from a request: the other services' transports."""

    def __init__(self, deps: Deps) -> None:
        self.app = SimpleNamespace(
            state=SimpleNamespace(
                platform=deps.platform, schedules=deps.schedules, clock=deps.clock
            )
        )
        self.state = SimpleNamespace(request_id=new_id())
        self.headers: dict[str, str] = {}


def _query(args: dict[str, Any]) -> dict[str, list[str]]:
    raw = args.get("query") or {}
    if not isinstance(raw, dict):
        raise InternalRefusal("invalid_request", "query must be an object.")
    out: dict[str, list[str]] = {}
    for key, value in raw.items():
        if key not in _QUERY_KEYS:
            raise InternalRefusal("invalid_filter", f"{key} is not a filter.")
        values = value if isinstance(value, list) else [value]
        out[key] = [str(v) for v in values if v is not None and str(v) != ""]
    return out


async def _context(cur: AsyncCursor, args: dict[str, Any], deps: Deps) -> AnalyticsContext:
    token = args.get("grant")
    if not isinstance(token, str) or not token:
        raise InternalRefusal("missing_grant", "Access grant required")
    await cur.execute("SELECT current_setting('app.tenant_id') AS t")
    tenant = (await cur.fetchone())["t"]
    grant = deps.verifier.verify_forwarded(token, tenant)
    return AnalyticsContext(grant=grant, cur=cur, request_id=new_id(), now=deps.clock())


async def _filters(ctx: AnalyticsContext, args: dict[str, Any]) -> Filters:
    return parse_filters(_query(args), await today_for(ctx))


def _op(deps: Deps, body):
    async def run(cur: AsyncCursor, args: dict[str, Any]) -> Any:
        try:
            ctx = await _context(cur, args, deps)
            return await body(ctx, args, _Request(deps))
        except ApiError as exc:
            raise InternalRefusal(exc.code, exc.message) from exc

    return run


async def _audit_results(ctx: AnalyticsContext, args: dict[str, Any], request) -> Any:
    group_by = args.get("groupBy") or "location"
    filters = await _filters(ctx, args)
    out = await summary.summary(ctx, filters, request, group_by=str(group_by))
    return out.model_dump(by_alias=True, mode="json")


async def _failed_questions(ctx: AnalyticsContext, args: dict[str, Any], request) -> Any:
    limit = args.get("limit", 10)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_QUESTIONS:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_QUESTIONS}.")
    filters = await _filters(ctx, args)
    page = await dashboard.questions(
        ctx, filters, request, sort="failureRate", order="desc", page=1, size=limit
    )
    return page.model_dump(by_alias=True, mode="json")


async def _actions_summary(ctx: AnalyticsContext, args: dict[str, Any], request) -> Any:
    filters = await _filters(ctx, args)
    out = await insights.action_insights(ctx, filters, request)
    return out.model_dump(by_alias=True, mode="json")


async def _schedule_completion(ctx: AnalyticsContext, args: dict[str, Any], request) -> Any:
    filters = await _filters(ctx, args)
    out = await insights.schedule_insights(ctx, filters, request)
    return out.model_dump(by_alias=True, mode="json")


async def _list_checklists(ctx: AnalyticsContext, args: dict[str, Any], request) -> Any:
    out = (await options.options(ctx, request)).model_dump(by_alias=True, mode="json")
    # Only what a filter needs; people (auditors, assignees, people seen) stay out (FR-010-03).
    return {key: out[key] for key in ("companies", "locations", "checklists", "unavailable")}


async def _people_names(ctx: AnalyticsContext, args: dict[str, Any], request) -> Any:
    out = await options.options(ctx, request)
    names = {
        c.name.strip()
        for c in (*out.auditors, *out.assignees, *out.people_seen)
        if c.name and c.name.strip()
    }
    return sorted(names, key=lambda n: (-len(n), n))


def create_analytics_internal_app(
    *,
    verifier: GrantVerifier | None = None,
    platform: Transport | None = None,
    schedules: Transport | None = None,
    clock: Callable[[], datetime] = utc_now,
    **kwargs: Any,
) -> FastAPI:
    if verifier is None:
        # The internal function's environment names only what it needs (T10).
        verifier = GrantVerifier(FORWARDED_BY, os.environ["GETAUDITS_ACCESS_JWKS_URL"])
        platform = platform or transport_for(
            os.environ.get("GETAUDITS_PLATFORM_FUNCTION"),
            os.environ.get("GETAUDITS_PLATFORM_INVOKE_URL"),
        )
        schedules = schedules or transport_for(
            os.environ.get("GETAUDITS_SCHEDULES_FUNCTION"),
            os.environ.get("GETAUDITS_SCHEDULES_INVOKE_URL"),
        )
    deps = Deps(verifier=verifier, platform=platform, schedules=schedules, clock=clock)
    ops = {
        "audit_results": _op(deps, _audit_results),
        "failed_questions": _op(deps, _failed_questions),
        "actions_summary": _op(deps, _actions_summary),
        "schedule_completion": _op(deps, _schedule_completion),
        "list_checklists": _op(deps, _list_checklists),
        "people_names": _op(deps, _people_names),
    }
    return create_internal_app("analytics", ops, **kwargs)


class _App:
    """The deployed app, built from the environment on its first event (the lifespan start),
    so importing this module (tests, the OpenAPI export) needs no settings."""

    def __init__(self) -> None:
        self._app: FastAPI | None = None

    async def __call__(self, scope, receive, send) -> None:
        if self._app is None:
            self._app = create_analytics_internal_app()
        await self._app(scope, receive, send)


app = _App()
