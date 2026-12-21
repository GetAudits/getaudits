"""Analytics service settings: the shared ones plus the access grant keys and the internal
functions it reads (007 plan A4 to A6, A16)."""

from getaudits_shared.settings import BaseServiceSettings


class AnalyticsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # Internal functions (AWS) or their local apps (local runs, 127.0.0.1 only).
    audits_function: str | None = None
    audits_invoke_url: str | None = None
    actions_function: str | None = None
    actions_invoke_url: str | None = None
    schedules_function: str | None = None
    schedules_invoke_url: str | None = None
    platform_function: str | None = None
    platform_invoke_url: str | None = None
    # Configuration health reads published checklists from forms (009 T12).
    forms_function: str | None = None
    forms_invoke_url: str | None = None
