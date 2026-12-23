"""The Brief (015 T2; FR-015-03 to 07; BR-015-01, 02; plan A1 to A4).

One call returns what needs the caller and how things stand:

- actions: open actions assigned to the caller, overdue first (action view only);
- drafts: audits the caller started and has not submitted, reopened ones included, from the
  audits service (`my_drafts`), because this service forgets an audit when it is reopened
  (research R2);
- upcoming: audits due for the caller today and in the next 7 days (schedule view only);
- position: the average score of the last 30 days in the caller's scope, its change from the
  30 days before, the audits completed, and the location with the lowest average.

Each list holds at most `ITEMS` items and the full count. A service that cannot be reached
leaves its list null and is named in `unavailable`; the rest still answers (FR-015-06).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError

from getaudits_analytics.access import VIEW, Context
from getaudits_analytics.filters import DEFAULT_DAYS, Filters, today_for
from getaudits_analytics.internal import call
from getaudits_analytics.routes.home import (
    LocationScore,
    MyAction,
    Period,
    Reader,
    UpcomingAudit,
    _Camel,
    _change,
    _round,
    previous,
)

router = APIRouter(tags=["brief"])

ITEMS = 5
UPCOMING_DAYS = 7
# The schedules operation's most; the Brief shows `ITEMS` and counts the rest.
UPCOMING_LIMIT = 50


class Draft(_Camel):
    audit_id: str
    report_no: str
    location_name: str
    checklist_name: str
    time_zone: str
    started_at: datetime
    updated_at: datetime
    reopened: bool


class ActionList(_Camel):
    items: list[MyAction]
    total: int


class DraftList(_Camel):
    items: list[Draft]
    total: int


class UpcomingList(_Camel):
    items: list[UpcomingAudit]
    total: int


class Position(_Camel):
    average_score: float | None
    previous_average: float | None
    change: float | None
    completed: int
    attention: LocationScore | None


class BriefOut(_Camel):
    period: Period
    previous_period: Period
    actions: ActionList | None
    drafts: DraftList | None
    upcoming: UpcomingList | None
    position: Position
    unavailable: list[str]


class BriefReader(Reader):
    """The home's reader plus the Brief's own lists."""

    async def actions(self) -> ActionList:
        now = self.ctx.now
        await self.cur.execute(
            "SELECT action_id, number, title, status, priority, due_at, location_name,"
            " count(*) OVER () AS total FROM analytics.action_facts"
            " WHERE %(user)s = ANY(assignee_ids) AND status <> 'closed' AND NOT archived"
            " ORDER BY (due_at IS NOT NULL AND due_at < %(now)s) DESC, due_at NULLS LAST,"
            " number LIMIT %(top)s",
            {"user": self.ctx.user_id, "now": now, "top": ITEMS},
        )
        rows = await self.cur.fetchall()
        return ActionList(
            items=[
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
                for r in rows
            ],
            total=rows[0]["total"] if rows else 0,
        )

    async def drafts(self) -> DraftList | None:
        try:
            out = await call(
                self.state.audits,
                "audits",
                "my_drafts",
                self.ctx.tenant_id,
                user_id=self.ctx.user_id,
                limit=ITEMS,
            )
        except ApiError:
            self.unavailable.add("audits")
            return None
        return DraftList(
            items=[Draft.model_validate(item) for item in out["items"]], total=out["total"]
        )

    async def due(self) -> UpcomingList | None:
        try:
            out = await call(
                self.state.schedules,
                "schedules",
                "upcoming",
                self.ctx.tenant_id,
                user_id=self.ctx.user_id,
                days=UPCOMING_DAYS,
                limit=UPCOMING_LIMIT,
            )
        except ApiError:
            self.unavailable.add("schedules")
            return None
        items = out["items"]
        return UpcomingList(
            items=[UpcomingAudit.model_validate(item) for item in items[:ITEMS]],
            total=len(items),
        )

    async def position(self, filters: Filters) -> Position:
        average = (await self.score(filters))[0]
        before = (await self.score(previous(filters)))[0]
        completed = (await self.counts(filters, with_progress=False)).completed
        lowest = [
            r
            for r in await self.grouped(filters, "location_id", "location_name", 1)
            if r["average"] is not None
        ]
        attention = (
            LocationScore(
                location_id=lowest[0]["id"],
                location_name=lowest[0]["name"],
                average_score=_round(lowest[0]["average"]),
                audits=lowest[0]["audits"],
            )
            if lowest
            else None
        )
        return Position(
            average_score=average,
            previous_average=before,
            change=_change(average, before),
            completed=completed,
            attention=attention,
        )


@router.get(
    "/brief",
    response_model=BriefOut,
    response_model_by_alias=True,
    summary="What needs the caller and how things stand, for the Brief",
)
async def brief(ctx: Context, request: Request) -> BriefOut:
    capsules = ctx.require(VIEW)
    reader = BriefReader(ctx, request, capsules)
    today = await today_for(ctx)
    filters = Filters(date_from=today - timedelta(days=DEFAULT_DAYS - 1), date_to=today)
    before = previous(filters)
    return BriefOut(
        period=Period(date_from=filters.date_from, date_to=filters.date_to),
        previous_period=Period(date_from=before.date_from, date_to=before.date_to),
        actions=await reader.actions() if ctx.sees_actions else None,
        drafts=await reader.drafts(),
        upcoming=await reader.due() if ctx.sees_schedules else None,
        position=await reader.position(filters),
        unavailable=sorted(reader.unavailable),
    )
