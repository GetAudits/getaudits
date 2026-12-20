"""Media service settings: the shared ones plus the access grant keys and the internal functions
of audits and actions, which hand out short links to their files (plan A7)."""

from getaudits_shared.settings import BaseServiceSettings


class MediaSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # The audits and actions internal functions (AWS) or their local apps (127.0.0.1 only).
    audits_function: str | None = None
    audits_invoke_url: str | None = None
    actions_function: str | None = None
    actions_invoke_url: str | None = None
