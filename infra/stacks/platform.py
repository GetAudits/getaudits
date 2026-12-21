"""`platform` stack: the platform service of one stage (plan, AWS resources; FR-001-16, 20).

Built from the shared ServiceStack (003 plan A11): API and migration functions, HTTP API, RDS
Proxy with the platform_app secret, pinned-connection alarm. The platform adds what is its own:
the three Cognito admin calls of the users API (002 T11) and the KMS key that signs access
grants for the other module services (003 plan A4, ADR-005), and the internal function the
actions, reports and notifications services invoke for people and places (006 plan A3, A4).
Its consumer stores every module's `activity.recorded` events in the audit trail (009 T16,
plan A11).
"""

from __future__ import annotations

from aws_cdk import CfnOutput, RemovalPolicy
from aws_cdk import aws_iam as iam
from aws_cdk import aws_kms as kms
from constructs import Construct

from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.service import ServiceStack

API_PREFIX = "/api/platform"


class PlatformStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        stage: str,
        image_tag: str,
        events: EventsStack,
        **kwargs,
    ) -> None:
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="platform",
            image_tag=image_tag,
            repository=base.platform_repository,
            proxy_group=base.platform_proxy_group,
            api_environment={
                # 002 T11: the users API invites, disables and enables people (plan A11).
                "GETAUDITS_USER_POOL_ID": base.user_pool.user_pool_id,
                "GETAUDITS_IDENTITY": "cognito",
            },
            **kwargs,
        )
        self.add_consumer(events.queues["platform"])
        # Only the three admin calls the identity adapter makes, on this stage's pool only.
        self.api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:AdminCreateUser",
                    "cognito-idp:AdminDisableUser",
                    "cognito-idp:AdminEnableUser",
                ],
                resources=[base.user_pool.user_pool_arn],
            )
        )

        # Access grants: ES256 with an asymmetric KMS key; the private key never leaves KMS.
        # Kept on stack deletion, so grants in flight stay verifiable until they expire.
        self.grant_key = kms.Key(
            self,
            "AccessGrantKey",
            description=f"getaudits-{stage} access grant signing key (ADR-005)",
            key_spec=kms.KeySpec.ECC_NIST_P256,
            key_usage=kms.KeyUsage.SIGN_VERIFY,
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["kms:Sign", "kms:GetPublicKey"],
                resources=[self.grant_key.key_arn],
            )
        )
        self.api_function.add_environment("GETAUDITS_ACCESS_SIGNER", "kms")
        self.api_function.add_environment("GETAUDITS_ACCESS_KMS_KEY_ID", self.grant_key.key_id)

        # Public API keys (011 plan A6, T10): a new key joins the public-api stack's usage plan,
        # found by its fixed name, and a revoked one is disabled. Names, not references, so this
        # stack does not depend on that one.
        self.api_function.add_environment(
            "GETAUDITS_PUBLIC_API_USAGE_PLAN", f"getaudits-{stage}-public"
        )
        gateway = f"arn:{self.partition}:apigateway:{self.region}::"
        self.api_function.add_to_role_policy(
            iam.PolicyStatement(actions=["apigateway:GET"], resources=[f"{gateway}/usageplans"])
        )
        self.api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["apigateway:POST"],
                resources=[f"{gateway}/apikeys", f"{gateway}/usageplans/*/keys"],
            )
        )
        self.api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["apigateway:PATCH", "apigateway:DELETE"],
                resources=[f"{gateway}/apikeys/*"],
            )
        )

        # Where other services fetch the grant signer's public keys (the JWKS document).
        self.access_keys_url = f"{self.http_api.api_endpoint}{API_PREFIX}/access-keys.json"
        # People, places and custom fields for the actions, reports and notifications services
        # (006 plan A3, A4, A20); they are granted invoke in their own stacks.
        self.add_internal()
        CfnOutput(self, "AccessGrantKeyId", value=self.grant_key.key_id)
