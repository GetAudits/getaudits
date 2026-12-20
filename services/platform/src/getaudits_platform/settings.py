"""Platform service settings: the shared ones plus the identity provider (plan A11)."""

from pathlib import Path

from getaudits_shared.access_grant import KmsSigner, LocalSigner, Signer
from getaudits_shared.settings import BaseServiceSettings

from getaudits_platform.api_keys import ApiGatewayKeys, GatewayKeys, NoGatewayKeys
from getaudits_platform.identity import CognitoIdentity, FakeIdentity, IdentityProvider


class PlatformSettings(BaseServiceSettings):
    user_pool_id: str = ""
    identity: str = "cognito"  # "cognito" or "fake" (local stack and tests only)
    fake_identity_log: str = ""
    # Access grants (003 plan A4): "kms" in AWS, "local" with a PEM key file on the local stack.
    access_signer: str = ""
    access_key_file: str = ""
    access_kms_key_id: str = ""
    # 011 plan A6: the name of the public API usage plan new keys join (`getaudits-<stage>-public`,
    # made by the public-api stack); empty on the local stack and in tests.
    public_api_usage_plan: str = ""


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


def grant_signer_from(settings: BaseServiceSettings | None) -> Signer | None:
    """The access grant signer the settings ask for, or None (grant calls then get 503)."""
    if not isinstance(settings, PlatformSettings):
        return None
    if settings.access_signer == "local" and settings.access_key_file:
        return LocalSigner.from_pem_file(Path(settings.access_key_file))
    if settings.access_signer == "kms" and settings.access_kms_key_id:
        import boto3

        client = boto3.client("kms", region_name=settings.region)
        return KmsSigner(client, settings.access_kms_key_id)
    return None


def gateway_keys_from(settings: BaseServiceSettings | None) -> GatewayKeys:
    """API Gateway key registration when a usage plan is configured (011 plan A6), else none."""
    if isinstance(settings, PlatformSettings) and settings.public_api_usage_plan:
        import boto3

        client = boto3.client("apigateway", region_name=settings.region)
        return ApiGatewayKeys(client, settings.public_api_usage_plan)
    return NoGatewayKeys()
