"""Platform service settings: the shared ones plus the identity provider (plan A11)."""

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from getaudits_shared.access_grant import KmsSigner, LocalSigner, Signer
from getaudits_shared.settings import BaseServiceSettings
from pydantic import Field

from getaudits_platform.api_keys import ApiGatewayKeys, GatewayKeys, NoGatewayKeys
from getaudits_platform.billing import Catalogue, bundled_catalogue, parse_catalogue
from getaudits_platform.identity import CognitoIdentity, FakeIdentity, IdentityProvider
from getaudits_platform.razorpay import Provider, Razorpay
from getaudits_platform.sign_in_limits import SignInLimits
from getaudits_platform.sign_up import SignUpConfig
from getaudits_platform.sms import FakeSms, SmsSender, SnsSms

log = logging.getLogger(__name__)


class PlatformSettings(BaseServiceSettings):
    user_pool_id: str = ""
    identity: str = "cognito"  # "cognito" or "fake" (local stack and tests only)
    fake_identity_log: str = ""
    # 009 T29 (plan A17): the local fake issuer that mints tokens for code sign-ins.
    fake_issuer_url: str = ""
    # 009 T29: text messages for mobile codes. "sns" in AWS once the runbook's SMS steps are done,
    # "fake" on the local stack and in tests, empty when SMS is not set up (mobile sign-in off).
    sms: str = ""
    fake_sms_log: str = ""
    sms_sender_id: str = ""
    sms_entity_id: str = ""
    sms_template_id: str = ""
    # The verify message's own DLT template; empty uses `sms_template_id` (one shared text).
    sms_verify_template_id: str = ""
    # Access grants (003 plan A4): "kms" in AWS, "local" with a PEM key file on the local stack.
    access_signer: str = ""
    access_key_file: str = ""
    access_kms_key_id: str = ""
    # 011 plan A6: the name of the public API usage plan new keys join (`getaudits-<stage>-public`,
    # made by the public-api stack); empty on the local stack and in tests.
    public_api_usage_plan: str = ""
    # 009 T18 (plan A19): Razorpay. In AWS the keys and the plan catalogue come from the Secrets
    # Manager secret `getaudits-<stage>-razorpay` (JSON: keyId, keySecret, webhookSecret, plans),
    # set by the product owner; locally and in tests they are given directly. None set: billing
    # shows the plan and says checkout is not set up.
    razorpay_secret_name: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_base_url: str = "https://api.razorpay.com/v1"
    billing_plans: str = ""
    # 022: whose Razorpay plan ids in plans.json apply; empty: none, so checkout is off.
    stage: str = ""
    # 008 plan A5, 009 FR-009-34: where Contact support on the billing page writes to.
    support_email: str | None = None
    # 027: the code of GetAudits' own organisation. Its Owner is the first product owner on the
    # staff pages; empty: there are no staff pages.
    staff_tenant: str = ""
    # 027: the site's address, for links in emails.
    public_origin: str = ""
    # 021: sign-up for a free trial (FR-021-07; spec open question 3).
    # 026: failed sign-ins one address may have in 15 minutes before it must wait.
    sign_in_failures: int = 20
    sign_up_enabled: bool = True
    sign_up_per_hour: int = 3
    sign_up_per_day: int = 50
    trial_days: int = 14
    # The key for the email and address hashes; Terraform sets it in AWS, empty locally.
    sign_up_hash_key: str = ""


class InternalSettings(PlatformSettings):
    """For the internal function (033). Other services invoke it, so it reads no tokens and is given
    no issuer, client or key address; the region is the one Lambda runs in."""

    region: str = Field(default_factory=lambda: os.environ.get("AWS_REGION", ""))
    cognito_issuer: str = ""
    cognito_client_id: str = ""
    jwks_url: str = ""


def identity_from(settings: BaseServiceSettings | None) -> IdentityProvider | None:
    """The provider the settings ask for, or None when none is configured (calls then get 503)."""
    if not isinstance(settings, PlatformSettings):
        return None
    if settings.identity == "fake":
        return FakeIdentity(
            Path(settings.fake_identity_log) if settings.fake_identity_log else None,
            issuer_url=settings.fake_issuer_url,
        )
    if settings.user_pool_id:
        import boto3

        client = boto3.client("cognito-idp", region_name=settings.region)
        return CognitoIdentity(client, settings.user_pool_id)
    return None


def sms_from(settings: BaseServiceSettings | None) -> SmsSender | None:
    """The SMS sender the settings ask for, or None when SMS is not set up."""
    if not isinstance(settings, PlatformSettings):
        return None
    if settings.sms == "fake":
        return FakeSms(Path(settings.fake_sms_log) if settings.fake_sms_log else None)
    if settings.sms == "sns":
        import boto3

        return SnsSms(
            boto3.client("sns", region_name=settings.region),
            sender_id=settings.sms_sender_id,
            entity_id=settings.sms_entity_id,
            template_id=settings.sms_template_id,
            verify_template_id=settings.sms_verify_template_id,
        )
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


@dataclass(frozen=True)
class BillingSetup:
    """Razorpay and the plan catalogue (009 T18); `provider` is None when checkout is not set up."""

    provider: Provider | None
    webhook_secret: str
    catalogue: Catalogue


def billing_from(settings: BaseServiceSettings | None) -> BillingSetup:
    """Billing as the settings give it; a missing or unreadable secret leaves checkout off."""
    if not isinstance(settings, PlatformSettings):
        return BillingSetup(None, "", bundled_catalogue(""))
    values = {
        "keyId": settings.razorpay_key_id,
        "keySecret": settings.razorpay_key_secret,
        "webhookSecret": settings.razorpay_webhook_secret,
        "plans": settings.billing_plans,
    }
    if settings.razorpay_secret_name:
        import boto3

        client = boto3.client("secretsmanager", region_name=settings.region)
        try:
            stored = json.loads(
                client.get_secret_value(SecretId=settings.razorpay_secret_name)["SecretString"]
            )
        except Exception:
            log.exception("the Razorpay secret could not be read; checkout is off")
            return BillingSetup(None, "", bundled_catalogue(settings.stage))
        values = {key: stored.get(key, "") for key in values}
    plans = values["plans"]
    given = parse_catalogue(plans if isinstance(plans, str) else json.dumps(plans))
    catalogue = given if given.plans else bundled_catalogue(settings.stage)
    provider = (
        Razorpay(values["keyId"], values["keySecret"], settings.razorpay_base_url)
        if values["keyId"] and values["keySecret"]
        else None
    )
    return BillingSetup(provider, values["webhookSecret"] or "", catalogue)


def sign_in_limits_from(settings: BaseServiceSettings | None) -> SignInLimits:
    """026: the failures one address may have; defaults without platform settings."""
    if not isinstance(settings, PlatformSettings):
        return SignInLimits()
    return SignInLimits(password=settings.sign_in_failures)


def sign_up_from(settings: BaseServiceSettings | None) -> SignUpConfig:
    """021: the sign-up limits and the trial's length; defaults without platform settings."""
    if not isinstance(settings, PlatformSettings):
        return SignUpConfig()
    return SignUpConfig(
        enabled=settings.sign_up_enabled,
        per_hour=settings.sign_up_per_hour,
        per_day=settings.sign_up_per_day,
        trial_days=settings.trial_days,
        hash_key=settings.sign_up_hash_key,
    )
