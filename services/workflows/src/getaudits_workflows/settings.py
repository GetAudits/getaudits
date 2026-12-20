"""Workflows service settings: the shared ones plus the access grant keys, the platform's
internal function and where approval signatures are kept."""

from getaudits_shared.settings import BaseServiceSettings


class WorkflowsSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # The platform's internal function (AWS) or its local app (127.0.0.1 only): approvers of
    # the next level are resolved when a decision completes a level (009 plan A4).
    platform_function: str | None = None
    platform_invoke_url: str | None = None

    # Private bucket for approval signatures (AWS; plan A5). Without it, local runs may use a
    # folder instead (`GETAUDITS_LOCAL_BLOBS_*`).
    workflow_files_bucket: str | None = None
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None
