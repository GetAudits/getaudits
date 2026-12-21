"""AI insights (feature 010 T12; FR-010-02, 03, 15, 16, 17; plan A4, A14).

The management view's AI insights tab asks for three to five observations about the period and
filters on the page. The service reads the figures with the person's own access grant (the same
read tools Copilot uses, so the figures follow what the person may see), sends them with names
and contact details taken out, and asks for one structured answer. Each observation comes back
with the figures it rests on and a link to the analytics page that shows them.

Insights are kept for the day per person and filter set (`copilot.insights`), so opening the tab
again costs nothing (`GET /insights` never calls the model). Refresh asks again and replaces
them; a tenant has at most `REFRESHES` a day.

The key includes the person (a deviation from A14's tenant-wide key): two people with different
access must not share figures.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from getaudits_shared.access_grant import HEADER
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.wording import wording_problems
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints, model_validator

from getaudits_copilot import drafts, prompts
from getaudits_copilot.access import COPILOT, USE, Context, CopilotContext
from getaudits_copilot.guard import before_model
from getaudits_copilot.privacy import Redactor
from getaudits_copilot.routes.chat import people_names
from getaudits_copilot.routes.drafts import LABEL, Camel, draft_with_one_retry
from getaudits_copilot.routes.settings import ensure_ai_on
from getaudits_copilot.tools import MAX_IDS, run_tool

router = APIRouter(tags=["copilot"])

REFRESHES = 5  # a tenant's Refresh presses a day (plan A14)
MAX_TOKENS = 4_000
MAX_OBSERVATIONS = 5
MAX_TEXT = 400
MAX_DAYS = 366
NO_INSIGHTS = "Could not write insights for these figures. Try Refresh later."
NO_FIGURES = "There are no figures to look at for these filters yet."
# The figures insights read: the four read tools, with the arguments each is run with.
SOURCES: dict[str, dict[str, Any]] = {
    "audit_results": {"groupBy": "location"},
    "failed_questions": {"limit": 10},
    "actions_summary": {},
    "schedule_completion": {},
}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "observations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "figures": {"type": "string"},
                    "source": {"type": "string", "enum": list(SOURCES)},
                },
                "required": ["text", "figures", "source"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["observations"],
    "additionalProperties": False,
}

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class InsightFilters(Camel):
    """The page's period and filters that the read tools take (the other filters on the page are
    not applied to insights; the tab says so)."""

    start: date = Field(alias="from")
    end: date = Field(alias="to")
    company_ids: list[Id] = Field(default_factory=list, max_length=MAX_IDS)
    location_ids: list[Id] = Field(default_factory=list, max_length=MAX_IDS)
    checklist_ids: list[Id] = Field(default_factory=list, max_length=MAX_IDS)

    @model_validator(mode="after")
    def _period(self) -> InsightFilters:
        if self.end < self.start:
            raise ValueError("The period must end on or after its first day.")
        if (self.end - self.start).days >= MAX_DAYS:
            raise ValueError(f"The period can be at most {MAX_DAYS} days.")
        return self

    def canonical(self) -> dict[str, Any]:
        return {
            "from": self.start.isoformat(),
            "to": self.end.isoformat(),
            "companyIds": sorted(set(self.company_ids)),
            "locationIds": sorted(set(self.location_ids)),
            "checklistIds": sorted(set(self.checklist_ids)),
        }

    def key(self) -> str:
        text = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()


class InsightsIn(InsightFilters):
    # True for Refresh: ask again even when today's insights exist (counts toward REFRESHES).
    refresh: bool = False


class Observation(Camel):
    text: str
    figures: str
    label: str
    link: str


class Insight(Camel):
    day: date
    created_at: datetime
    observations: list[Observation]
    # FR-010-16: shown with every AI result.
    label: str = LABEL


class InsightsOut(Camel):
    insight: Insight | None
    refreshes_left: int
    note: str | None = None


def _filters_query(
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    company: Annotated[list[Id] | None, Query(max_length=MAX_IDS)] = None,
    location: Annotated[list[Id] | None, Query(max_length=MAX_IDS)] = None,
    checklist: Annotated[list[Id] | None, Query(max_length=MAX_IDS)] = None,
) -> InsightFilters:
    try:
        return InsightFilters.model_validate(
            {
                "from": start,
                "to": end,
                "companyIds": company or [],
                "locationIds": location or [],
                "checklistIds": checklist or [],
            }
        )
    except ValueError as exc:
        raise ApiError(422, "invalid_filters", _first_error(exc)) from exc


def _first_error(exc: ValueError) -> str:
    errors = getattr(exc, "errors", None)
    if callable(errors):
        for error in errors():
            return str(error.get("msg", "The filters are not valid.")).removeprefix("Value error, ")
    return "The filters are not valid."


async def _cached(ctx: CopilotContext, day: date, key: str) -> Insight | None:
    await ctx.cur.execute(
        "SELECT day, created_at, observations FROM copilot.insights"
        " WHERE user_id = %s AND day = %s AND filter_hash = %s",
        (ctx.grant.user_id, day, key),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        return None
    return Insight(
        day=row["day"],
        created_at=row["created_at"],
        observations=[Observation(**o) for o in row["observations"]],
    )


async def _refreshes_used(ctx: CopilotContext, day: date) -> int:
    await ctx.cur.execute("SELECT count FROM copilot.insight_refreshes WHERE day = %s", (day,))
    row = await ctx.cur.fetchone()
    return row["count"] if row else 0


async def _count_refresh(ctx: CopilotContext, day: date) -> int:
    """Count one Refresh; 429 once the tenant has used today's. Raising rolls the count back."""
    await ctx.cur.execute(
        "INSERT INTO copilot.insight_refreshes (tenant_id, day, count)"
        " VALUES (current_setting('app.tenant_id'), %s, 1)"
        " ON CONFLICT (tenant_id, day) DO UPDATE"
        " SET count = copilot.insight_refreshes.count + 1 RETURNING count",
        (day,),
    )
    used = (await ctx.cur.fetchone())["count"]
    if used > REFRESHES:
        raise ApiError(
            429,
            "ai_insights_refresh_limit",
            f"Insights can be refreshed {REFRESHES} times a day for your organisation."
            " Try again tomorrow.",
        )
    return used


def _today(ctx: CopilotContext) -> date:
    return ctx.now.date()


@router.get(
    "/insights",
    response_model=InsightsOut,
    response_model_by_alias=True,
    summary="Today's AI insights for these filters, if any (never calls the model)",
)
async def get_insights(
    ctx: Context,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    company: Annotated[list[Id] | None, Query(max_length=MAX_IDS)] = None,
    location: Annotated[list[Id] | None, Query(max_length=MAX_IDS)] = None,
    checklist: Annotated[list[Id] | None, Query(max_length=MAX_IDS)] = None,
) -> InsightsOut:
    ctx.require(COPILOT, USE)
    await ensure_ai_on(ctx)
    filters = _filters_query(start, end, company, location, checklist)
    day = _today(ctx)
    insight = await _cached(ctx, day, filters.key())
    return InsightsOut(insight=insight, refreshes_left=REFRESHES - await _refreshes_used(ctx, day))


@router.post(
    "/insights",
    response_model=InsightsOut,
    response_model_by_alias=True,
    summary="AI insights for these filters: today's if kept, otherwise new ones",
    responses={
        422: {"description": "The model declined, or no insights passed the checks"},
        429: {"description": "Allowance, per person limit or today's refreshes used up"},
    },
)
async def create_insights(
    body: InsightsIn, ctx: Context, request: Request
) -> InsightsOut | JSONResponse:
    ctx.require(COPILOT, USE)
    await ensure_ai_on(ctx)
    day = _today(ctx)
    key = body.key()
    kept = await _cached(ctx, day, key)
    used = await _refreshes_used(ctx, day)
    if kept is not None:
        if not body.refresh:
            return InsightsOut(insight=kept, refreshes_left=REFRESHES - used)
        used = await _count_refresh(ctx, day)

    grant = request.headers.get(HEADER, "").strip()
    redactor = Redactor(await people_names(request, ctx, grant))
    figures, links = await _read_figures(request, ctx, grant, body, redactor)
    if not figures:
        return InsightsOut(insight=kept, refreshes_left=REFRESHES - used, note=NO_FIGURES)

    await before_model(ctx, request)
    filters = body.canonical()
    asked = (
        f"Today is {day.isoformat()}. The period is {filters['from']} to {filters['to']}.\n\n"
        + "\n\n".join(f"Source {name}:\n{content}" for name, content in figures.items())
    )
    result = await draft_with_one_retry(
        ctx,
        request,
        system=prompts.INSIGHTS_SYSTEM,
        messages=[{"role": "user", "content": asked}],
        schema=SCHEMA,
        build=lambda raw: _observations(raw, links, redactor),
        max_tokens=MAX_TOKENS,
        effort="low",
        no_result=NO_INSIGHTS,
    )
    if isinstance(result, JSONResponse):
        return result
    insight = Insight(day=day, created_at=ctx.now, observations=result)
    await _keep(ctx, day, key, filters, insight)
    return InsightsOut(insight=insight, refreshes_left=REFRESHES - used)


async def _read_figures(
    request: Request,
    ctx: CopilotContext,
    grant: str,
    body: InsightFilters,
    redactor: Redactor,
) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """Each source's figures (redacted JSON) and its label and link; sources that could not be
    read are left out, so the model is never asked about them."""
    figures: dict[str, str] = {}
    links: dict[str, dict[str, Any]] = {}
    args = body.canonical()
    for name, extra in SOURCES.items():
        result = await run_tool(
            request.app.state.analytics, ctx.tenant_id, grant, name, {**args, **extra}, redactor
        )
        if result.is_error or result.figure is None:
            continue
        figures[name] = result.content
        links[name] = result.figure
    return figures, links


def _observations(
    raw: dict[str, Any], links: dict[str, dict[str, Any]], redactor: Redactor
) -> list[Observation]:
    """The model's observations, checked (FR-010-16); DraftError sends them back once."""
    items = raw.get("observations")
    if not isinstance(items, list) or not items:
        raise drafts.DraftError(["give at least one observation"])
    problems: list[str] = []
    out: list[Observation] = []
    for n, item in enumerate(items[:MAX_OBSERVATIONS], 1):
        text = str(item.get("text", "")).strip() if isinstance(item, dict) else ""
        numbers = str(item.get("figures", "")).strip() if isinstance(item, dict) else ""
        source = item.get("source") if isinstance(item, dict) else None
        if not text or not numbers:
            problems.append(f"observation {n} needs text and figures")
            continue
        if len(text) > MAX_TEXT or len(numbers) > MAX_TEXT:
            problems.append(f"observation {n} is longer than {MAX_TEXT} characters")
        if source not in links:
            problems.append(f"observation {n} uses figures that were not given ({source})")
            continue
        problems += [f"observation {n}: {m}" for _, m in wording_problems([text, numbers])]
        link = links[source]
        out.append(
            Observation(
                text=redactor.restore(text),
                figures=redactor.restore(numbers),
                label=link["label"],
                link=link["link"],
            )
        )
    if problems:
        raise drafts.DraftError(problems)
    return out


async def _keep(
    ctx: CopilotContext, day: date, key: str, filters: dict[str, Any], insight: Insight
) -> None:
    """Keep today's insights for this person and filter set; earlier days are a cache that is
    no longer needed (plan A14)."""
    await ctx.cur.execute(
        "DELETE FROM copilot.insights WHERE user_id = %s AND day < %s", (ctx.grant.user_id, day)
    )
    await ctx.cur.execute("DELETE FROM copilot.insight_refreshes WHERE day < %s", (day,))
    await ctx.cur.execute(
        "INSERT INTO copilot.insights (id, tenant_id, user_id, day, filter_hash, filters,"
        " observations, created_at)"
        " VALUES (%s, current_setting('app.tenant_id'), %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, user_id, day, filter_hash) DO UPDATE"
        " SET observations = EXCLUDED.observations, created_at = EXCLUDED.created_at",
        (
            new_id(),
            ctx.grant.user_id,
            day,
            key,
            Jsonb(filters),
            Jsonb([o.model_dump() for o in insight.observations]),
            insight.created_at,
        ),
    )
