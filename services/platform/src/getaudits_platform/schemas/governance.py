"""Governance settings (feature 009 T14; FR-009-18, 20; plan A10)."""

from datetime import datetime
from typing import Literal

from getaudits_platform.schemas.base import ApiModel

Capture = Literal["off", "optional", "required"]
Accuracy = Literal["standard", "strict"]
DateFormat = Literal["D MMM YYYY", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"]


class GovernanceIn(ApiModel):
    capture_at_start: Capture
    capture_at_completion: Capture
    stamp_photos: bool
    gallery_photo_details: bool
    accuracy: Accuracy
    date_format: DateFormat


class GovernanceOut(GovernanceIn):
    # Metres a position may be off by and still count (standard 100, strict 25).
    accuracy_meters: int
    updated_at: datetime | None
    updated_by: str | None


class MeGovernance(ApiModel):
    """What every screen needs: capture rules for audits and the tenant's date format."""

    capture_at_start: Capture
    capture_at_completion: Capture
    stamp_photos: bool
    gallery_photo_details: bool
    accuracy_meters: int
    date_format: DateFormat
