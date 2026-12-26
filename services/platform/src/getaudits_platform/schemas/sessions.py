"""Who is signed in (feature 031; FR-031-01 to 05)."""

from datetime import datetime
from typing import Literal

from getaudits_platform.schemas.base import ApiModel


class SessionOut(ApiModel):
    id: str
    user_id: str
    name: str
    email: str
    is_owner: bool
    device: str
    # Two letters, when the site's front door knows it.
    country: str | None
    started_at: datetime
    last_seen_at: datetime
    status: Literal["active", "ended"]
    # The session this request came from.
    current: bool
    # Whether the caller may end it.
    can_end: bool


class SessionsEnded(ApiModel):
    ended: int
