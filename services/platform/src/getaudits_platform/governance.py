"""Reading a tenant's governance settings (feature 009 T14; FR-009-18, 20; plan A10).

A tenant without a stored row uses DEFAULTS; Reset to defaults stores them. The API, `/me` and
the internal `governance` operation all read through `read_governance`.
"""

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
        " updated_at, updated_by FROM platform.governance_settings"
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


def me_fields(settings: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "capture_at_start",
        "capture_at_completion",
        "stamp_photos",
        "gallery_photo_details",
        "accuracy_meters",
        "date_format",
    )
    return {key: settings[key] for key in keys}
