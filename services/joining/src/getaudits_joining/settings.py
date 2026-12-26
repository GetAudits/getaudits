"""Joining service settings: the shared ones plus the access grant keys, the platform's internal
function, the key for link hashes and the site's address for the links in emails."""

from getaudits_shared.settings import BaseServiceSettings


class JoiningSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # The platform's internal function (AWS) or its local app (127.0.0.1 only).
    platform_function: str | None = None
    platform_invoke_url: str | None = None

    # Hashes the secrets in links and the addresses of visitors. Random for each stage.
    joining_link_key: str
    # Where the link in an email leads, for example https://app.example.com.
    public_origin: str
