"""Governance settings (feature 009 T14; FR-009-18, 20; plan A10)."""

from datetime import datetime
from typing import Literal

from pydantic import model_validator

from getaudits_platform.schemas.base import ApiModel

Capture = Literal["off", "optional", "required"]
Accuracy = Literal["standard", "strict"]
IdleMinutes = Literal[5, 15, 30, 60, 240, 480]
MaxHours = Literal[0, 12, 24, 168]
SecondStepRule = Literal["nobody", "admins", "everyone"]
DateFormat = Literal["D MMM YYYY", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"]


class GovernanceIn(ApiModel):
    capture_at_start: Capture
    capture_at_completion: Capture
    stamp_photos: bool
    gallery_photo_details: bool
    accuracy: Accuracy
    date_format: DateFormat


class SignInIn(ApiModel):
    """Sign-in methods and password expiry (009 T29; FR-009-35, 37): at least one method on."""

    password_sign_in: bool
    mobile_sign_in: bool
    password_expiry_days: Literal[0, 90, 180]
    # Left out by a client built before it: the saved choice stays.
    session_idle_minutes: IdleMinutes | None = None
    session_max_hours: MaxHours | None = None
    second_step_rule: SecondStepRule | None = None

    @model_validator(mode="after")
    def _one_method(self) -> "SignInIn":
        if not (self.password_sign_in or self.mobile_sign_in):
            raise ValueError("Keep at least one sign-in method on")
        return self


class GovernanceOut(GovernanceIn):
    # Metres a position may be off by and still count (standard 100, strict 25).
    accuracy_meters: int
    # 009 T29; defaults keep the response compatible for clients built before them.
    password_sign_in: bool = True
    mobile_sign_in: bool = False
    password_expiry_days: int = 0
    session_idle_minutes: int = 15
    session_max_hours: int = 0
    second_step_rule: SecondStepRule = "nobody"
    # The sign-in service's rule for every tenant, shown read only (FR-009-37).
    min_password_length: int = 10
    # Whether this deployment can send SMS; mobile sign-in cannot be turned on without it.
    sms_available: bool = False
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
    # 009 T29: how people sign in here, and the password rule the change password screen shows.
    password_sign_in: bool = True
    mobile_sign_in: bool = False
    min_password_length: int = 10
    # Minutes without activity before the host signs the person out.
    session_idle_minutes: int = 15
