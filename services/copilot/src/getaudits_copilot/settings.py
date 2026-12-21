"""Copilot service settings: the shared ones plus the access grant keys and the model (plan A2,
A3, A9)."""

from getaudits_shared.settings import BaseServiceSettings
from pydantic import Field

# 010 T1 (plan A2, research R2, R3): Claude Opus 5.5 on the Bedrock Messages API endpoint, held
# in one setting so the product owner can change the model without code (spec Q4). Where
# inference runs is deployment configuration, never written in code: `GETAUDITS_AI_REGION`, or
# the service's own region. The runbook names an EU region with in-region only routing, so
# requests stay in that region rather than taking the global route (spec Q3).
DEFAULT_MODEL = "anthropic.claude-opus-5-5"
DEFAULT_MONTHLY_TOKENS = 2_000_000


class CopilotSettings(BaseServiceSettings):
    # Public keys of the platform's access grant signer (`/api/platform/access-keys.json`).
    access_jwks_url: str

    # "bedrock" in AWS; "scripted" on the local stack and in tests, which never call a model.
    ai_backend: str = "scripted"
    ai_model: str = DEFAULT_MODEL
    ai_region: str | None = None
    # Model tokens a tenant may use in a calendar month (UTC), input and output together.
    # 0 stops every model call.
    ai_monthly_tokens: int = Field(default=DEFAULT_MONTHLY_TOKENS, ge=0)
    # Answers the scripted client gives, as a JSON file (local stack and e2e only).
    ai_script_file: str | None = None
    # 010 T6 (plan A8): private bucket for Convert document uploads (AWS; files under
    # `uploads/` expire after a day). Without it, local runs may use a folder and an HMAC secret
    # (`GETAUDITS_LOCAL_BLOBS_*`).
    uploads_bucket: str | None = None
    # 010 T7 (plan A13, research R10): the analytics internal function the read tools ask (AWS),
    # or its local app (127.0.0.1 only).
    analytics_function: str | None = None
    analytics_invoke_url: str | None = None
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None

    def model_region(self) -> str:
        """Where the model runs: the AI region if set, else the service's own region."""
        return self.ai_region or self.region
