"""Platform service settings: the shared ones plus the identity provider (plan A11)."""

from pathlib import Path

from getaudits_shared.settings import BaseServiceSettings

from getaudits_platform.identity import CognitoIdentity, FakeIdentity, IdentityProvider


class PlatformSettings(BaseServiceSettings):
    user_pool_id: str = ""
    identity: str = "cognito"  # "cognito" or "fake" (local stack and tests only)
    fake_identity_log: str = ""


def identity_from(settings: BaseServiceSettings | None) -> IdentityProvider | None:
    """The provider the settings ask for, or None when none is configured (calls then get 503)."""
    if not isinstance(settings, PlatformSettings):
        return None
    if settings.identity == "fake":
        return FakeIdentity(
            Path(settings.fake_identity_log) if settings.fake_identity_log else None
        )
    if settings.user_pool_id:
        import boto3

        client = boto3.client("cognito-idp", region_name=settings.region)
        return CognitoIdentity(client, settings.user_pool_id)
    return None
