"""Schedule wizard picks (004 T11; FR-004-03)."""

from getaudits_platform.schemas.base import ApiModel


class PickLocation(ApiModel):
    id: str
    name: str
    code: str = ""
    time_zone: str
    company_id: str
    tags: list[str]


class PickPerson(ApiModel):
    id: str
    name: str
    email: str | None = None
    tags: list[str]


class SchedulePicksOut(ApiModel):
    """Active locations of one company in the caller's schedules scope, and the people the
    caller may assign: everyone active with `schedule:portal:others`, otherwise themselves."""

    locations: list[PickLocation]
    users: list[PickPerson]
