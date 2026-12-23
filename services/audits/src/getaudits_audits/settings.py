"""Audits service settings: the shared ones plus where to find the access grant keys."""

from getaudits_shared.settings import BaseServiceSettings


class AuditsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # Private bucket for attachments (AWS). Without it, local runs may use a folder instead.
    audit_files_bucket: str | None = None
    # Local runs and tests only: a folder and an HMAC secret (`GETAUDITS_LOCAL_BLOBS_*`).
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None
    # 009 T15 (plan A10): the platform's internal function (AWS) or its local app (127.0.0.1).
    platform_function: str | None = None
    platform_invoke_url: str | None = None
    # 019 T3 (plan A4): the forms internal function (AWS) or its local app, for picture links.
    forms_function: str | None = None
    forms_invoke_url: str | None = None
