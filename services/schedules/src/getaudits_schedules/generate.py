"""Occurrences of a schedule between now and its horizon (004 plan A1, A3, A4; BR-004-01, 05).

`plan` is pure: dates from the rule, a window per date in each location's time zone, then one
occurrence per location and checklist (mode any) or per location, checklist and assignee (mode
each). Windows that have already ended are left out. `insert` writes them idempotently: the
unique slot (schedule, location, checklist, assignee key, local date) makes a repeat a no-op, so
an occurrence edited on its own keeps its day (BR-004-03).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import local_window
from psycopg import AsyncCursor

from getaudits_schedules.recurrence import Rule, dates

HORIZON_DAYS = 90
MAX_OCCURRENCES = 20000  # in one horizon; a larger schedule should be split


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    time_zone: str
    company_id: str


@dataclass(frozen=True)
class Checklist:
    id: str
    name: str


@dataclass(frozen=True)
class Occurrence:
    location: Place
    checklist: Checklist
    assignee_ids: tuple[str, ...]
    assignee_key: str
    slot_date: date
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True)
class Series:
    """What the generator needs from a schedule."""

    rule: Rule
    start_time: time
    duration_minutes: int
    mode: str
    locations: tuple[Place, ...]
    checklists: tuple[Checklist, ...]
    assignee_ids: tuple[str, ...]
    # With "responsible only": the assignees of each location; others get none.
    by_location: dict[str, tuple[str, ...]] | None = None

    def assignees_at(self, location_id: str) -> tuple[str, ...]:
        if self.by_location is None:
            return self.assignee_ids
        return self.by_location.get(location_id, ())


def series_of(row: dict[str, Any]) -> Series:
    """The series a stored schedule row describes (its resolved lists, plan A6)."""
    resolved = row["resolved"]
    by_location = None
    if row["responsible_only"]:
        by_location = {
            loc: tuple(ids) for loc, ids in (resolved.get("assigneesByLocation") or {}).items()
        }
    return Series(
        rule=Rule.model_validate(row["rule"]),
        start_time=row["start_time"],
        duration_minutes=row["duration_minutes"],
        mode=row["assignee_mode"],
        locations=tuple(
            Place(p["id"], p["name"], p["timeZone"], p["companyId"]) for p in resolved["locations"]
        ),
        checklists=tuple(Checklist(c["id"], c["name"]) for c in resolved["checklists"]),
        assignee_ids=tuple(p["id"] for p in resolved["assignees"]),
        by_location=by_location,
    )


def horizon(now: datetime) -> date:
    return now.date() + timedelta(days=HORIZON_DAYS)


def plan(series: Series, now: datetime, until: date | None = None) -> list[Occurrence]:
    """Occurrences whose window ends after now, on dates up to the horizon, in start order."""
    last = until or horizon(now)
    # A location east of UTC is already on tomorrow's date: start one day back and let the
    # "window ends after now" check drop what has passed.
    first = now.date() - timedelta(days=1)
    out: list[Occurrence] = []
    for day in dates(series.rule, first, last):
        for place in series.locations:
            starts, ends = local_window(
                day, series.start_time, series.duration_minutes, place.time_zone
            )
            if ends <= now:
                continue
            people = series.assignees_at(place.id)
            if not people:
                continue
            for checklist in series.checklists:
                if series.mode == "each":
                    out.extend(
                        Occurrence(place, checklist, (person,), person, day, starts, ends)
                        for person in people
                    )
                else:
                    out.append(Occurrence(place, checklist, people, "", day, starts, ends))
    out.sort(key=lambda o: (o.starts_at, o.location.id, o.checklist.id, o.assignee_key))
    return out


INSERT = (
    "INSERT INTO schedules.occurrences (id, tenant_id, schedule_id, location_id, location_name,"
    " time_zone, company_id, company_name, checklist_id, checklist_name, assignee_ids,"
    " assignee_key, mode, slot_date, starts_at, ends_at, locked)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
    " ON CONFLICT (tenant_id, schedule_id, location_id, checklist_id, assignee_key, slot_date)"
    " DO NOTHING"
)


async def insert(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    schedule_id: str,
    company_name: str,
    mode: str,
    locked: bool,
    occurrences: list[Occurrence],
) -> None:
    if not occurrences:
        return
    await cur.executemany(
        INSERT,
        [
            (
                new_id(),
                tenant_id,
                schedule_id,
                o.location.id,
                o.location.name,
                o.location.time_zone,
                o.location.company_id,
                company_name,
                o.checklist.id,
                o.checklist.name,
                list(o.assignee_ids),
                o.assignee_key,
                mode,
                o.slot_date,
                o.starts_at,
                o.ends_at,
                locked,
            )
            for o in occurrences
        ],
    )
