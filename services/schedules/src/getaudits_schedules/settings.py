"""Schedules service settings: the shared ones plus where to find the access grant keys."""

from getaudits_shared.settings import BaseServiceSettings


class SchedulesSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str
    # Public API (011 T9): the platform (locations, people) and audits (checklists) internal
    # functions in AWS, or their local apps on this machine (local runs, 127.0.0.1 only).
    platform_function: str | None = None
    platform_invoke_url: str | None = None
    audits_function: str | None = None
    audits_invoke_url: str | None = None
