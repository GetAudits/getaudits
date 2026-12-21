"""Home page figures (007 T10; FR-007-06, 08; plan A5, A6, A7; BR-007-01 to 04).

One call returns every panel the user may see, for the page's filters (FR-007-01):

- audits summary: completed and in progress audits from the fact copies; scheduled and missed
  occurrences from the schedules service (schedule access only); each with the previous period of
  the same length;
- score summary: average of audit percentages (BR-007-03), bands above 90, 70 to 89 and below
  70, and active locations with no submitted audit (from the platform's locations);
- score trend: average and completed audits per month for the 12 months ending with the period;
- checklist scores (lowest first), locations needing attention (lowest 10) and top failures (the
  questions failed most often, 10);
- my upcoming audits (next 7 days, schedule access) and my open actions (action access).

Scores never include audits in progress (FR-007-05). A figure that needs another service shows
as null with that service named in `unavailable` when the service cannot be reached, rather than
failing the whole page or guessing.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request
from getaudits_shared.access_grant import GrantCapsule
from getaudits_shared.errors import ApiError
from psycopg import AsyncCursor, sql
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_analytics.access import VIEW, AnalyticsContext, Context
from getaudits_analytics.filters import FilterQuery, Filters
from getaudits_analytics.internal import call
from getaudits_analytics.scope import (
    audit_where,
    include_in_progress,
    resolve_where,
    tagged_locations,
)

router = APIRouter(tags=["home"])

TOP = 10
CHECKLISTS = 20
UPCOMING_DAYS = 7
LOCATIONS_PAGE = 5000


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Period(_Camel):
    date_from: date
    date_to: date


class AuditCounts(_Camel):
    completed: int
    in_progress: int
    total: int
    scheduled: int | None = None
    missed: int | None = None


class AuditsSummary(_Camel):
    current: AuditCounts
    previous: AuditCounts
    completed_change: float | None
    """Percentage change of completed audits against the previous period; null when it had
    none."""


class ScoreSummary(_Camel):
    average_score: float | None
    previous_average: float | None
    change: float | None
    """Points between the two averages."""
    above_90: int
    from_70_to_89: int
    below_70: int
    locations_not_audited: int | None = None


class TrendPoint(_Camel):
    month: date
    average_score: float | None
    completed: int


class ChecklistScore(_Camel):
    checklist_id: str
    checklist_name: str | None
    average_score: float | None
    audits: int


class LocationScore(_Camel):
    location_id: str
    location_name: str | None
    average_score: float | None
    audits: int


class Failure(_Camel):
    checklist_id: str
    checklist_name: str | None
    question_id: str
    question_text: str | None
    failed: int
    answered: int
    failure_rate: float


class UpcomingAudit(_Camel):
    id: str
    location_id: str
    location_name: str | None
    checklist_id: str
    checklist_name: str | None
    time_zone: str
    starts_at: datetime
    ends_at: datetime
    status: str


class MyAction(_Camel):
    action_id: str
    number: str
    title: str | None
    status: str
    priority: str | None
    due_at: datetime | None
    overdue: bool
    location_name: str | None


class HomeOut(_Camel):
    period: Period
    previous_period: Period
    audits_summary: AuditsSummary
    score_summary: ScoreSummary
    score_trend: list[TrendPoint]
    checklist_scores: list[ChecklistScore]
    locations_attention: list[LocationScore]
    top_failures: list[Failure]
    my_upcoming: list[UpcomingAudit] | None = None
    my_actions: list[MyAction] | None = None
    unavailable: list[str] = []


def previous(filters: Filters) -> Filters:
    """The period of the same length just before (FR-007-06)."""
    days = (filters.date_to - filters.date_from).days + 1
    end = filters.date_from - timedelta(days=1)
    return _with_dates(filters, end - timedelta(days=days - 1), end)


def _with_dates(filters: Filters, start: date, end: date) -> Filters:
    return Filters(
        date_from=start,
        date_to=end,
        company_ids=filters.company_ids,
        checklist_ids=filters.checklist_ids,
        location_ids=filters.location_ids,
        location_tag_ids=filters.location_tag_ids,
        fields=filters.fields,
        failed_only=filters.failed_only,
        person_seen_ids=filters.person_seen_ids,
    )


def _round(value: Any) -> float | None:
    return None if value is None else round(float(value), 2)


class Reader:
    """The figures of one home call: scope, filters and the other services."""

    def __init__(
        self, ctx: AnalyticsContext, request: Request, capsules: list[GrantCapsule]
    ) -> None:
        self.ctx = ctx
        self.cur: AsyncCursor = ctx.cur
        self.state = request.app.state
        self.capsules = capsules
        self.unavailable: set[str] = set()
        self._tagged: dict[tuple[str, ...], list[str]] = {}

    async def where(self, filters: Filters, *, scores: bool, alias: str = "a") -> sql.Composable:
        return await resolve_where(
            self.cur,
            self.state.platform,
            self.ctx.tenant_id,
            self.capsules,
            filters,
            alias=alias,
            scores=scores,
        )

    async def counts(self, filters: Filters, with_progress: bool) -> AuditCounts:
        where = await self.where(filters, scores=False)
        # The in progress count is its own figure; `total` follows the tenant setting (FR-007-05).
        progress_where = await self._in_progress_where(filters)
        await self.cur.execute(
            sql.SQL(
                "SELECT count(*) FILTER (WHERE a.status = 'submitted') AS completed,"
                " (SELECT count(*) FROM analytics.audit_facts p WHERE {progress}) AS in_progress"
                " FROM analytics.audit_facts a WHERE {where}"
            ).format(where=where, progress=progress_where)
        )
        row = await self.cur.fetchone()
        completed, in_progress = row["completed"], row["in_progress"]
        total = completed + (in_progress if with_progress else 0)
        return AuditCounts(completed=completed, in_progress=in_progress, total=total)

    async def _in_progress_where(self, filters: Filters) -> sql.Composable:
        tagged = await self._tags(filters)
        base = audit_where(
            self.capsules, filters, alias="p", tag_location_ids=tagged, in_progress=True
        )
        return sql.SQL("{} AND p.status = 'in_progress'").format(base)

    async def _tags(self, filters: Filters) -> list[str] | None:
        if not filters.location_tag_ids:
            return None
        key = filters.location_tag_ids
        if key not in self._tagged:
            self._tagged[key] = await tagged_locations(self.state.platform, self.ctx.tenant_id, key)
        return self._tagged[key]

    async def schedule_counts(self, filters: Filters) -> tuple[int, int] | None:
        """Planned and missed occurrences in scope and the location, checklist and company
        filters (the answer filters do not apply to occurrences)."""
        scope = narrowed_scope(self.capsules, filters)
        args: dict[str, Any] = {
            "from": filters.date_from.isoformat(),
            "to": filters.date_to.isoformat(),
            "scope": scope,
        }
        locations = await self._filter_locations(filters)
        if locations is not None:
            args["location_ids"] = locations
        if filters.checklist_ids:
            args["checklist_ids"] = list(filters.checklist_ids)
        try:
            out = await call(
                self.state.schedules, "schedules", "occurrence_counts", self.ctx.tenant_id, **args
            )
        except ApiError:
            self.unavailable.add("schedules")
            return None
        rows = out["rows"]
        return sum(r["planned"] for r in rows), sum(r["missed"] for r in rows)

    async def _filter_locations(self, filters: Filters) -> list[str] | None:
        """The location filter and the location tag filter together, or None for any."""
        chosen = set(filters.location_ids) if filters.location_ids else None
        tagged = await self._tags(filters)
        if tagged is not None:
            chosen = set(tagged) if chosen is None else chosen & set(tagged)
        return None if chosen is None else sorted(chosen)

    async def score(self, filters: Filters) -> tuple[float | None, int, int, int]:
        where = await self.where(filters, scores=True)
        await self.cur.execute(
            sql.SQL(
                "SELECT avg(a.percentage) AS average,"
                " count(*) FILTER (WHERE a.percentage >= 90) AS above_90,"
                " count(*) FILTER (WHERE a.percentage >= 70 AND a.percentage < 90) AS mid,"
                " count(*) FILTER (WHERE a.percentage < 70) AS below_70"
                " FROM analytics.audit_facts a WHERE {}"
            ).format(where)
        )
        row = await self.cur.fetchone()
        return _round(row["average"]), row["above_90"], row["mid"], row["below_70"]

    async def locations_not_audited(self, filters: Filters) -> int | None:
        """Active locations in scope and the filters with no submitted audit in the period."""
        try:
            active = await self._active_locations(filters)
        except ApiError:
            self.unavailable.add("platform")
            return None
        if not active:
            return 0
        where = await self.where(filters, scores=True)
        await self.cur.execute(
            sql.SQL(
                "SELECT count(DISTINCT a.location_id) AS audited FROM analytics.audit_facts a"
                " WHERE {} AND a.location_id = ANY({}::text[])"
            ).format(where, sql.Literal(sorted(active)))
        )
        row = await self.cur.fetchone()
        return len(active) - row["audited"]

    async def _active_locations(self, filters: Filters) -> set[str]:
        args: dict[str, Any] = {"status": "active", "limit": LOCATIONS_PAGE}
        if filters.location_tag_ids:
            args["tag_ids"] = list(filters.location_tag_ids)
        if filters.location_ids:
            args["ids"] = list(filters.location_ids)
        found: set[str] = set()
        after = None
        while True:
            page = await call(
                self.state.platform,
                "platform",
                "locations",
                self.ctx.tenant_id,
                **args,
                after=after,
            )
            for loc in page["locations"]:
                company, location = loc["companyId"], loc["id"]
                if filters.company_ids and company not in filters.company_ids:
                    continue
                if any(c.covers_location(company, location) for c in self.capsules):
                    found.add(location)
            after = page.get("next")
            if not after:
                return found

    async def trend(self, filters: Filters) -> list[TrendPoint]:
        end = filters.date_to.replace(day=1)
        start = _months_back(end, 11)
        last = _months_back(end, -1) - timedelta(days=1)
        where = await self.where(_with_dates(filters, start, last), scores=True)
        await self.cur.execute(
            sql.SQL(
                "SELECT date_trunc('month', a.audit_date)::date AS month,"
                " avg(a.percentage) AS average, count(*) AS completed"
                " FROM analytics.audit_facts a WHERE {} GROUP BY 1"
            ).format(where)
        )
        by_month = {r["month"]: r for r in await self.cur.fetchall()}
        points = []
        for i in range(12):
            month = _months_back(start, -i)
            row = by_month.get(month)
            points.append(
                TrendPoint(
                    month=month,
                    average_score=_round(row["average"]) if row else None,
                    completed=row["completed"] if row else 0,
                )
            )
        return points

    async def grouped(self, filters: Filters, column: str, name: str, limit: int) -> list[dict]:
        where = await self.where(filters, scores=True)
        await self.cur.execute(
            sql.SQL(
                "SELECT a.{col} AS id, max(a.{name}) AS name, avg(a.percentage) AS average,"
                " count(*) AS audits FROM analytics.audit_facts a WHERE {where}"
                " GROUP BY a.{col} ORDER BY avg(a.percentage) ASC NULLS LAST, a.{col}"
                " LIMIT {limit}"
            ).format(
                col=sql.Identifier(column),
                name=sql.Identifier(name),
                where=where,
                limit=sql.Literal(limit),
            )
        )
        return list(await self.cur.fetchall())

    async def failures(self, filters: Filters) -> list[Failure]:
        where = await self.where(filters, scores=True)
        await self.cur.execute(
            sql.SQL(
                "SELECT f.checklist_id, max(a.checklist_name) AS checklist_name, f.question_id,"
                " max(f.question_text) AS question_text,"
                " count(*) FILTER (WHERE f.failed) AS failed,"
                " count(*) FILTER (WHERE NOT f.not_applicable) AS answered"
                " FROM analytics.answer_facts f JOIN analytics.audit_facts a"
                " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id"
                " WHERE {} GROUP BY f.checklist_id, f.question_id"
                " HAVING count(*) FILTER (WHERE f.failed) > 0"
                " ORDER BY failed DESC, f.checklist_id, f.question_id LIMIT {}"
            ).format(where, sql.Literal(TOP))
        )
        return [
            Failure(
                checklist_id=r["checklist_id"],
                checklist_name=r["checklist_name"],
                question_id=r["question_id"],
                question_text=r["question_text"],
                failed=r["failed"],
                answered=r["answered"],
                failure_rate=round(100 * r["failed"] / r["answered"], 2) if r["answered"] else 0,
            )
            for r in await self.cur.fetchall()
        ]

    async def upcoming(self) -> list[UpcomingAudit] | None:
        try:
            out = await call(
                self.state.schedules,
                "schedules",
                "upcoming",
                self.ctx.tenant_id,
                user_id=self.ctx.user_id,
                days=UPCOMING_DAYS,
                limit=TOP,
            )
        except ApiError:
            self.unavailable.add("schedules")
            return None
        return [UpcomingAudit.model_validate(item) for item in out["items"]]

    async def my_actions(self) -> list[MyAction]:
        """Open actions assigned to the caller, overdue first (BR-007-04)."""
        now = self.ctx.now
        await self.cur.execute(
            "SELECT action_id, number, title, status, priority, due_at, location_name"
            " FROM analytics.action_facts WHERE %(user)s = ANY(assignee_ids)"
            " AND status <> 'closed' AND NOT archived"
            " ORDER BY (due_at IS NOT NULL AND due_at < %(now)s) DESC, due_at NULLS LAST,"
            " number LIMIT %(top)s",
            {"user": self.ctx.user_id, "now": now, "top": TOP},
        )
        return [
            MyAction(
                action_id=r["action_id"],
                number=r["number"],
                title=r["title"],
                status=r["status"],
                priority=r["priority"],
                due_at=r["due_at"],
                overdue=r["due_at"] is not None and r["due_at"] < now,
                location_name=r["location_name"],
            )
            for r in await self.cur.fetchall()
        ]


def narrowed_scope(capsules: list[GrantCapsule], filters: Filters) -> list[dict[str, list[str]]]:
    """The capsules' dimensions with the company filter folded in: a capsule limited to other
    companies drops out, and an unlimited one is limited to the chosen companies."""
    out = []
    chosen = list(filters.company_ids)
    for c in capsules:
        entities = list(c.entity_ids)
        if chosen:
            entities = [e for e in entities if e in chosen] if entities else chosen
            if not entities:
                continue
        out.append(
            {
                "entity_ids": entities,
                "location_ids": list(c.location_ids),
                "checklist_ids": list(c.checklist_ids),
                "department_ids": list(c.department_ids),
                "checklist_tag_ids": list(c.checklist_tag_ids),
            }
        )
    return out


def _months_back(month: date, n: int) -> date:
    """The first of the month `n` months before `month` (negative goes forward)."""
    index = month.year * 12 + month.month - 1 - n
    return date(index // 12, index % 12 + 1, 1)


def _change(now: float | None, before: float | None) -> float | None:
    if now is None or before is None:
        return None
    return round(now - before, 2)


def _growth(now: int, before: int) -> float | None:
    if before == 0:
        return None
    return round(100 * (now - before) / before, 2)


@router.get(
    "/home",
    response_model=HomeOut,
    response_model_by_alias=True,
    summary="Every home panel the caller may see, for the page's filters",
)
async def home(ctx: Context, filters: FilterQuery, request: Request) -> HomeOut:
    capsules = ctx.require(VIEW)
    reader = Reader(ctx, request, capsules)
    before = previous(filters)
    with_progress = await include_in_progress(ctx.cur)

    current = await reader.counts(filters, with_progress)
    prior = await reader.counts(before, with_progress)
    if ctx.sees_schedules:
        for counts, period in ((current, filters), (prior, before)):
            planned = await reader.schedule_counts(period)
            if planned is not None:
                counts.scheduled, counts.missed = planned

    average, above, mid, below = await reader.score(filters)
    previous_average = (await reader.score(before))[0]
    checklists = await reader.grouped(filters, "checklist_id", "checklist_name", CHECKLISTS)
    locations = await reader.grouped(filters, "location_id", "location_name", TOP)

    return HomeOut(
        period=Period(date_from=filters.date_from, date_to=filters.date_to),
        previous_period=Period(date_from=before.date_from, date_to=before.date_to),
        audits_summary=AuditsSummary(
            current=current,
            previous=prior,
            completed_change=_growth(current.completed, prior.completed),
        ),
        score_summary=ScoreSummary(
            average_score=average,
            previous_average=previous_average,
            change=_change(average, previous_average),
            above_90=above,
            from_70_to_89=mid,
            below_70=below,
            locations_not_audited=await reader.locations_not_audited(filters),
        ),
        score_trend=await reader.trend(filters),
        checklist_scores=[
            ChecklistScore(
                checklist_id=r["id"],
                checklist_name=r["name"],
                average_score=_round(r["average"]),
                audits=r["audits"],
            )
            for r in checklists
        ],
        locations_attention=[
            LocationScore(
                location_id=r["id"],
                location_name=r["name"],
                average_score=_round(r["average"]),
                audits=r["audits"],
            )
            for r in locations
        ],
        top_failures=await reader.failures(filters),
        my_upcoming=await reader.upcoming() if ctx.sees_schedules else None,
        my_actions=await reader.my_actions() if ctx.sees_actions else None,
        unavailable=sorted(reader.unavailable),
    )
