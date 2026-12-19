"""Actions service settings: the shared ones plus the access grant keys and the evidence files."""

from getaudits_shared.settings import BaseServiceSettings


class ActionsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # Private bucket for evidence (AWS, plan A11). Without it, local runs may use a folder.
    action_files_bucket: str | None = None
    # Local runs and tests only: a folder and an HMAC secret (`GETAUDITS_LOCAL_BLOBS_*`).
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None

    # The platform's internal function (AWS) or its local app (local runs, 127.0.0.1 only):
    # places, people and custom fields an action copies or checks when it is raised (plan A3).
    platform_function: str | None = None
    platform_invoke_url: str | None = None

    # HMAC key for third-party sign-in codes (plan A12; Secrets Manager in AWS).
    third_party_secret: str | None = None
