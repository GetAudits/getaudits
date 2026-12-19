"""Reports service settings: the shared ones plus the access grant keys."""

from getaudits_shared.settings import BaseServiceSettings


class ReportsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # The audits internal function (AWS) or its local app (local runs, 127.0.0.1 only): the
    # submitted audit a report is built from (plan A3, A4).
    audits_function: str | None = None
    audits_invoke_url: str | None = None
    # The platform's internal function or local app: the location's address (T19).
    platform_function: str | None = None
    platform_invoke_url: str | None = None
