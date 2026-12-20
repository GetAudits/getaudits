"""Notifications service settings: the shared ones plus the access grant keys and the platform
internal function that resolves recipients (plan A4, A20)."""

from getaudits_shared.settings import BaseServiceSettings


class NotificationsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # The platform's internal function (AWS) or its local app (local runs, 127.0.0.1 only):
    # users, roles and the people at a hierarchy level, resolved at send time (plan A20).
    platform_function: str | None = None
    platform_invoke_url: str | None = None
