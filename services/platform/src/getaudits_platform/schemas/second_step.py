"""The second step at sign-in (feature 031 T3)."""

from pydantic import Field

from getaudits_platform.schemas.base import ApiModel


class SecondStepKey(ApiModel):
    """Shown once, while setting up: never stored or logged by GetAudits."""

    key: str
    # What the picture holds, for an authenticator app to scan.
    uri: str


class SecondStepCode(ApiModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class SecondStepOff(SecondStepCode):
    password: str = Field(min_length=1, max_length=256)
