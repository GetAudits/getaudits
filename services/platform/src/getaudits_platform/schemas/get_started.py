"""Get started state of a tenant (feature 008 T4; plan A7)."""

from datetime import datetime
from typing import Literal

from getaudits_shared.industries import IndustryId

from getaudits_platform.schemas.base import ApiModel


class GetStartedOut(ApiModel):
    industry: str | None
    done: bool
    done_at: datetime | None


class GetStartedIn(ApiModel):
    """Either field may be left out. Done can only be set: Skip to home or finishing the page."""

    industry: IndustryId | None = None
    done: Literal[True] | None = None


class MeGetStarted(ApiModel):
    required: bool
    industry: str | None
