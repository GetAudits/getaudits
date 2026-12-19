"""Request and response models for the schedules API (004 T6; FR-004-01 to 12; plan A6)."""

from datetime import date, datetime, time
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

from getaudits_schedules.recurrence import Rule

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Minutes = Annotated[int, Field(ge=0, le=10080)]
MAX_LOCATIONS = 200
MAX_CHECKLISTS = 20
MAX_ASSIGNEES = 200


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class _Strict(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class LocationPicks(_Strict):
    tag_ids: list[Id] = Field(default_factory=list, max_length=50)
    location_ids: list[Id] = Field(default_factory=list, max_length=MAX_LOCATIONS)


class ChecklistPicks(_Strict):
    department_ids: list[Id] = Field(default_factory=list, max_length=50)
    checklist_ids: list[Id] = Field(default_factory=list, max_length=MAX_CHECKLISTS)


class AssigneePicks(_Strict):
    user_ids: list[Id] = Field(default_factory=list, max_length=MAX_ASSIGNEES)
    tag_ids: list[Id] = Field(default_factory=list, max_length=50)


class ResolvedLocation(_Strict):
    id: Id
    name: Name
    time_zone: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    company_id: Id


class ResolvedChecklist(_Strict):
    id: Id
    name: Name
    department_ids: list[Id] = Field(default_factory=list, max_length=50)
    tag_ids: list[Id] = Field(default_factory=list, max_length=50)


class Person(_Strict):
    id: Id
    name: Name


class Resolved(_Strict):
    """What the picks resolved to when the remote saved (plan A6), with names to show."""

    locations: list[ResolvedLocation] = Field(default_factory=list, max_length=MAX_LOCATIONS)
    checklists: list[ResolvedChecklist] = Field(default_factory=list, max_length=MAX_CHECKLISTS)
    assignees: list[Person] = Field(default_factory=list, max_length=MAX_ASSIGNEES)
    # Only with "responsible only": the assignees responsible for each location.
    assignees_by_location: dict[Id, list[Id]] | None = None

    @field_validator("locations", "checklists", "assignees")
    @classmethod
    def _no_repeats(cls, items: list[Any]) -> list[Any]:
        seen: dict[str, Any] = {}
        for item in items:
            seen.setdefault(item.id, item)
        return list(seen.values())


class ScheduleIn(_Strict):
    company_id: Id
    company_name: Name
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    category: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    description: Annotated[str, StringConstraints(max_length=2000)] = ""
    location_picks: LocationPicks = Field(default_factory=LocationPicks)
    checklist_picks: ChecklistPicks = Field(default_factory=ChecklistPicks)
    assignee_picks: AssigneePicks = Field(default_factory=AssigneePicks)
    assignee_mode: Literal["any", "each"]
    responsible_only: bool = False
    rule: Rule
    start_time: time
    duration_minutes: Annotated[int, Field(ge=15, le=10080)]
    due_soon_minutes: Minutes = 1440
    remind_before_start_minutes: list[Minutes] = Field(default_factory=list, max_length=5)
    remind_before_end_minutes: list[Minutes] = Field(default_factory=list, max_length=5)
    lock_default: bool = False
    late_minutes: Minutes = 0
    resolved: Resolved

    @field_validator("start_time")
    @classmethod
    def _minutes_only(cls, value: time) -> time:
        return value.replace(second=0, microsecond=0, tzinfo=None)

    @field_validator("remind_before_start_minutes", "remind_before_end_minutes")
    @classmethod
    def _sorted(cls, values: list[int]) -> list[int]:
        return sorted(set(values))


class ScheduleOut(_Camel):
    id: str
    company_id: str
    company_name: str
    title: str
    title_edited: bool
    category: str
    description: str
    location_picks: LocationPicks
    checklist_picks: ChecklistPicks
    assignee_picks: AssigneePicks
    assignee_mode: str
    responsible_only: bool
    rule: Rule
    start_time: str = Field(description="HH:MM, wall clock time in each location's time zone")
    duration_minutes: int
    due_soon_minutes: int
    remind_before_start_minutes: list[int]
    remind_before_end_minutes: list[int]
    lock_default: bool
    late_minutes: int
    resolved: Resolved
    horizon_until: date | None
    status: Literal["active", "archived"]
    occurrence_count: int = Field(0, description="Upcoming to-do occurrences")
    created_by: str
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class PreviewCount(_Camel):
    location_id: str
    location_name: str
    checklist_id: str
    checklist_name: str
    count: int


class PreviewWindow(_Camel):
    location_id: str
    location_name: str
    checklist_id: str
    checklist_name: str
    time_zone: str
    starts_at: datetime
    ends_at: datetime


class PreviewOut(_Camel):
    """What saving would create in the first 90 days (FR-004-08)."""

    total: int
    counts: list[PreviewCount]
    first: list[PreviewWindow]
    suggested_title: str
    horizon_until: date


class ActivityOut(_Camel):
    id: str
    at: datetime
    action: str
    user_id: str | None
    user_name: str | None = None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


Status = Literal["in_progress", "to_do", "due_soon", "missed", "completed", "skipped"]


class OccurrenceOut(_Camel):
    """One row of the occurrence list (FR-004-19). Status is worked out at read time."""

    id: str
    schedule_id: str
    title: str
    category: str
    frequency: str
    interval: int
    company_id: str
    company_name: str
    location_id: str
    location_name: str
    time_zone: str
    checklist_id: str
    checklist_name: str
    assignees: list[Person]
    mode: Literal["any", "each"]
    starts_at: datetime
    ends_at: datetime
    status: Status
    locked: bool
    edited: bool
    audit_id: str | None
    started_by: str | None
    started_by_name: str | None
    started_at: datetime | None
    completed_at: datetime | None
    skip_reason: str | None
    skipped_by_name: str | None
    skipped_at: datetime | None


class OccurrencePage(_Camel):
    """A page of occurrences with tab counts for the same filters (FR-004-21)."""

    items: list[OccurrenceOut]
    total: int
    page: int
    size: int
    counts: dict[Status, int]


class ScheduleBrief(_Camel):
    id: str
    title: str
    status: Literal["active", "archived"]
    rule: Rule


class OccurrenceDetail(OccurrenceOut):
    schedule: ScheduleBrief


class CalendarItem(_Camel):
    id: str
    schedule_id: str
    title: str
    location_name: str
    checklist_name: str
    time_zone: str
    starts_at: datetime
    ends_at: datetime
    status: Status


class CalendarOut(_Camel):
    items: list[CalendarItem]
    truncated: bool = Field(description="More occurrences matched than the calendar returns")


class SummaryGroup(_Camel):
    id: str
    name: str
    total: int
    counts: dict[Status, int]


class SummaryOut(_Camel):
    group_by: Literal["location", "checklist", "assignee"]
    groups: list[SummaryGroup]


class Option(_Camel):
    id: str
    name: str


class FilterOptionsOut(_Camel):
    """Choices for the occurrence filters, from what the caller can see (FR-004-20)."""

    companies: list[Option]
    locations: list[Option]
    checklists: list[Option]
    assignees: list[Option]
    created_by: list[Option]
    started_by: list[Option]
    categories: list[str]
    department_ids: list[str]


class OccurrenceEditIn(_Strict):
    """Edit this event (FR-004-14): the new local date and window, and optionally another of the
    schedule's checklists or other assignees."""

    date: date
    start_time: time
    duration_minutes: Annotated[int, Field(ge=15, le=10080)]
    checklist_id: Id | None = None
    assignees: list[Person] | None = Field(None, min_length=1, max_length=MAX_ASSIGNEES)


class ReassignIn(_Strict):
    assignees: list[Person] = Field(min_length=1, max_length=MAX_ASSIGNEES)


class ImportIn(_Strict):
    """Plan A12: rows the remote parsed from the CSV and resolved, at most 500."""

    rows: list[ScheduleIn] = Field(min_length=1, max_length=500)


class ImportOut(_Camel):
    created: int
    ids: list[str]


class SkipIn(_Strict):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
