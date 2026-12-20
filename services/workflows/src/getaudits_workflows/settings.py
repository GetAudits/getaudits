"""Workflows service settings: the shared ones plus the access grant keys."""

from getaudits_shared.settings import BaseServiceSettings


class WorkflowsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str
