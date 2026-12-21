"""Media service settings: the shared ones plus the access grant keys, the internal functions
of audits and actions, which hand out short links to their files (plan A7), and where media
reports are kept (plan A8)."""

from getaudits_shared.settings import BaseServiceSettings


class MediaSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # The audits and actions internal functions (AWS) or their local apps (127.0.0.1 only).
    audits_function: str | None = None
    audits_invoke_url: str | None = None
    actions_function: str | None = None
    actions_invoke_url: str | None = None

    # Private bucket for media report PDFs (AWS; 30 day lifecycle rule). Without it, local runs
    # may use a folder instead (`GETAUDITS_LOCAL_BLOBS_*`).
    media_files_bucket: str | None = None
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None
