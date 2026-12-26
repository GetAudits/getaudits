"""Reading a tenant's governance settings (feature 009 T14; FR-009-18, 20; plan A10).

A tenant without a stored row uses DEFAULTS; Reset to defaults stores them. The API, `/me` and
the internal `governance` operation all read through `read_governance`.
"""

from datetime import datetime, timedelta
from typing import Any

from psycopg import AsyncCursor

ACCURACY_METERS = {"standard": 100, "strict": 25}
DEFAULTS: dict[str, Any] = {
    "capture_at_start": "off",
    "capture_at_completion": "off",
    "stamp_photos": False,
    "gallery_photo_details": False,
    "accuracy": "standard",
    "date_format": "D MMM YYYY",
}
FIELDS = tuple(DEFAULTS)
# Sign-in (009 T29; FR-009-35 to 37; plan A17): saved on their own, never by Reset to defaults,
# so resetting location settings cannot lock anyone out.
SIGN_IN_DEFAULTS: dict[str, Any] = {
    "password_sign_in": True,
    "mobile_sign_in": False,
    "password_expiry_days": 0,
    # Minutes without activity before the browser signs the person out.
    "session_idle_minutes": 15,
    # Hours a session may last whatever the activity (031); 0 leaves the 30 day limit.
    "session_max_hours": 0,
    # Who needs a second step (031): nobody, admins or everyone.
    "second_step_rule": "nobody",
}
SIGN_IN_FIELDS = tuple(SIGN_IN_DEFAULTS)
# The user pool's minimum password length (plan A17; set in the base stack), shown read only.
MIN_PASSWORD_LENGTH = 10


async def read_governance(cur: AsyncCursor) -> dict[str, Any]:
    """The tenant's settings (the cursor's tenant), with `accuracy_meters`, `updated_at` and
    `updated_by`; the defaults when nothing is stored."""
    await cur.execute(
        "SELECT capture_at_start, capture_at_completion, stamp_photos, gallery_photo_details,"
        " accuracy, date_format, password_sign_in, mobile_sign_in, password_expiry_days,"
        " session_idle_minutes, session_max_hours, second_step_rule, updated_at, updated_by"
        " FROM platform.governance_settings"
    )
    row = await cur.fetchone()
    out = (
        dict(row)
        if row
        else {**DEFAULTS, **SIGN_IN_DEFAULTS, "updated_at": None, "updated_by": None}
    )
    out["accuracy_meters"] = ACCURACY_METERS[out["accuracy"]]
    out["min_password_length"] = MIN_PASSWORD_LENGTH
    return out


def password_expired(settings: dict[str, Any], changed_at: datetime, now: datetime) -> bool:
    """FR-009-37: a password older than the tenant's expiry must be changed before going on.
    Only where people sign in with a password; off (0 days) never expires."""
    days = settings["password_expiry_days"]
    return (
        bool(settings["password_sign_in"]) and days > 0 and changed_at + timedelta(days=days) <= now
    )


# What audits apply (the platform internal `governance` operation, 009 plan A10).
AUDIT_FIELDS = (
    "capture_at_start",
    "capture_at_completion",
    "stamp_photos",
    "gallery_photo_details",
    "accuracy_meters",
    "date_format",
)


def audit_fields(settings: dict[str, Any]) -> dict[str, Any]:
    return {key: settings[key] for key in AUDIT_FIELDS}


def me_fields(settings: dict[str, Any]) -> dict[str, Any]:
    keys = (
        *AUDIT_FIELDS,
        "password_sign_in",
        "mobile_sign_in",
        "min_password_length",
        "session_idle_minutes",
    )
    return {key: settings[key] for key in keys}
