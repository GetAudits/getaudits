"""Forms service settings: the shared ones plus where to find the access grant keys (ADR-005)."""

from getaudits_shared.settings import BaseServiceSettings


class FormsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # 008 plan A4: private bucket for files sent with template requests (AWS). Without it,
    # local runs may use a folder and an HMAC secret (`GETAUDITS_LOCAL_BLOBS_*`).
    template_requests_bucket: str | None = None
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None
    # 008 plan A5: where new template requests are emailed; unset means no email is sent.
    support_email: str | None = None
    # 008 plan A7: the platform's internal function (AWS) or its local app (127.0.0.1 only).
    platform_function: str | None = None
    platform_invoke_url: str | None = None
