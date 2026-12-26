"""Who needs a second step at sign-in (feature 031 T3; FR-031-09, 11).

GetAudits' own staff always do, whatever their organisation chose (033, FR-033-12).

Administrators are the Owner and everyone with a Full licence: only that licence can change the
settings and other people's access (`features.CONFIG_CEILING`).
"""

from collections.abc import Mapping
from typing import Any

from getaudits_shared.errors import ApiError


def covers(rule: str | None, user: Mapping[str, Any]) -> bool:
    if rule == "everyone" or user["is_staff"]:
        return True
    return rule == "admins" and (bool(user["is_owner"]) or user["licence_type"] == "FULL")


def needed(user: Mapping[str, Any]) -> bool:
    """The rule covers this person and they have not set theirs up."""
    return user["second_step_at"] is None and covers(user["second_step_rule"], user)


def refuse_if_needed(user: Mapping[str, Any]) -> None:
    if needed(user):
        raise ApiError(
            403,
            "second_step_needed",
            "Your organisation asks for a second step at sign-in. Set it up to go on.",
        )
