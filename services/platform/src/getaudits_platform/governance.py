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


async def read_governance(cur: AsyncCursor) -> dict[str, Any]:
    """The tenant's settings (the cursor's tenant), with `accuracy_meters`, `updated_at` and
    `updated_by`; the defaults when nothing is stored."""
    await cur.execute(
        "SELECT capture_at_start, capture_at_completion, stamp_photos, gallery_photo_details,"
        " accuracy, date_format, updated_at, updated_by FROM platform.governance_settings"
    )
    row = await cur.fetchone()
    out = dict(row) if row else {**DEFAULTS, "updated_at": None, "updated_by": None}
    out["accuracy_meters"] = ACCURACY_METERS[out["accuracy"]]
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
