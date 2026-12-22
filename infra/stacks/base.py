"""`base` stack: the stateful, shared resources of one stage (plan, AWS resources; FR-001-16).

VPC with one NAT gateway, Aurora PostgreSQL Serverless v2, Cognito with the pre token trigger,
the private web bucket and CloudFront. Termination protection is on. Sizes are plan choices;
costs are not verified. Deploys are run by the product owner; tests use synth only.
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecr as ecr
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_rds as rds
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_secretsmanager as secretsmanager
from constructs import Construct

LAMBDAS = Path(__file__).resolve().parents[1] / "lambdas"

# App routes (no file extension) get the page shell; files and remotes pass through unchanged,
# so a missing remote file stays a 404 instead of turning into the page.
SPA_REWRITE = """
function handler(event) {
  var request = event.request;
  var last = request.uri.split('/').pop();
  if (last.indexOf('.') === -1) { request.uri = '/index.html'; }
  return request;
}
"""


class BaseStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        stage: str,
        platform_api_domain: str | None = None,
        forms_api_domain: str | None = None,
        schedules_api_domain: str | None = None,
        audits_api_domain: str | None = None,
        actions_api_domain: str | None = None,
        reports_api_domain: str | None = None,
        notifications_api_domain: str | None = None,
        analytics_api_domain: str | None = None,
        workflows_api_domain: str | None = None,
        media_api_domain: str | None = None,
        copilot_api_domain: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, termination_protection=True, **kwargs)
        self.stage = stage

        self.vpc = ec2.Vpc(
            self,
            "Vpc",
            max_azs=2,
            nat_gateways=1,
            subnet_configuration=[
                ec2.SubnetConfiguration(name="public", subnet_type=ec2.SubnetType.PUBLIC),
                ec2.SubnetConfiguration(
                    name="private", subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
                ),
            ],
        )

        # Letters and digits only, so the password is safe inside a connection URL (migrations).
        self.master_secret = secretsmanager.Secret(
            self,
            "DatabaseMasterSecret",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"username":"postgres"}',  # noqa: S106 (user name only; password generated)
                generate_string_key="password",
                exclude_punctuation=True,
                password_length=32,
            ),
        )
        self.database = rds.DatabaseCluster(
            self,
            "Database",
            engine=rds.DatabaseClusterEngine.aurora_postgres(
                version=rds.AuroraPostgresEngineVersion.VER_16_9
            ),
            credentials=rds.Credentials.from_secret(self.master_secret),
            default_database_name="getaudits",
            writer=rds.ClusterInstance.serverless_v2("writer"),
            serverless_v2_min_capacity=0.5,
            serverless_v2_max_capacity=2,
            vpc=self.vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            storage_encrypted=True,
            removal_policy=RemovalPolicy.SNAPSHOT,
        )

        # The platform stack's RDS Proxy uses this group. It lives here, next to the database,
        # because the proxy construct adds a database ingress rule for its own group; with the
        # group in the platform stack that rule would make the two stacks depend on each other.
        self.platform_proxy_group = ec2.SecurityGroup(
            self,
            "PlatformProxyGroup",
            vpc=self.vpc,
            description="platform RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.platform_proxy_group, "platform proxy to database"
        )
        # The same for the forms service's proxy (003 T16).
        self.forms_proxy_group = ec2.SecurityGroup(
            self,
            "FormsProxyGroup",
            vpc=self.vpc,
            description="forms RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.forms_proxy_group, "forms proxy to database"
        )
        # And for the schedules service's proxy (004 T15).
        self.schedules_proxy_group = ec2.SecurityGroup(
            self,
            "SchedulesProxyGroup",
            vpc=self.vpc,
            description="schedules RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.schedules_proxy_group, "schedules proxy to database"
        )
        # And for the audits service's proxy (005 T17).
        self.audits_proxy_group = ec2.SecurityGroup(
            self,
            "AuditsProxyGroup",
            vpc=self.vpc,
            description="audits RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.audits_proxy_group, "audits proxy to database"
        )
        # And for the actions service's proxy (006 T7).
        self.actions_proxy_group = ec2.SecurityGroup(
            self,
            "ActionsProxyGroup",
            vpc=self.vpc,
            description="actions RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.actions_proxy_group, "actions proxy to database"
        )
        # And for the reports service's proxy (006 T18).
        self.reports_proxy_group = ec2.SecurityGroup(
            self,
            "ReportsProxyGroup",
            vpc=self.vpc,
            description="reports RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.reports_proxy_group, "reports proxy to database"
        )
        # And for the notifications service's proxy (006 T24).
        self.notifications_proxy_group = ec2.SecurityGroup(
            self,
            "NotificationsProxyGroup",
            vpc=self.vpc,
            description="notifications RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.notifications_proxy_group, "notifications proxy to database"
        )
        # And for the analytics service's proxy (007 T22).
        self.analytics_proxy_group = ec2.SecurityGroup(
            self,
            "AnalyticsProxyGroup",
            vpc=self.vpc,
            description="analytics RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.analytics_proxy_group, "analytics proxy to database"
        )
        # And for the workflows service's proxy (009 T6).
        self.workflows_proxy_group = ec2.SecurityGroup(
            self,
            "WorkflowsProxyGroup",
            vpc=self.vpc,
            description="workflows RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.workflows_proxy_group, "workflows proxy to database"
        )
        # And for the media service's proxy (009 T10).
        self.media_proxy_group = ec2.SecurityGroup(
            self,
            "MediaProxyGroup",
            vpc=self.vpc,
            description="media RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.media_proxy_group, "media proxy to database"
        )
        # And for the copilot service's proxy (010 T10).
        self.copilot_proxy_group = ec2.SecurityGroup(
            self,
            "CopilotProxyGroup",
            vpc=self.vpc,
            description="copilot RDS Proxy",
            allow_all_outbound=True,
        )
        self.database.connections.allow_default_port_from(
            self.copilot_proxy_group, "copilot proxy to database"
        )

        # The platform service's images. Here rather than in the platform stack, so the first
        # image can be pushed before the platform stack's functions are created (runbook).
        self.platform_repository = ecr.Repository(
            self,
            "PlatformImages",
            repository_name=f"getaudits-{stage}-platform",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.forms_repository = ecr.Repository(
            self,
            "FormsImages",
            repository_name=f"getaudits-{stage}-forms",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.schedules_repository = ecr.Repository(
            self,
            "SchedulesImages",
            repository_name=f"getaudits-{stage}-schedules",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.audits_repository = ecr.Repository(
            self,
            "AuditsImages",
            repository_name=f"getaudits-{stage}-audits",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.actions_repository = ecr.Repository(
            self,
            "ActionsImages",
            repository_name=f"getaudits-{stage}-actions",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.reports_repository = ecr.Repository(
            self,
            "ReportsImages",
            repository_name=f"getaudits-{stage}-reports",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.notifications_repository = ecr.Repository(
            self,
            "NotificationsImages",
            repository_name=f"getaudits-{stage}-notifications",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.analytics_repository = ecr.Repository(
            self,
            "AnalyticsImages",
            repository_name=f"getaudits-{stage}-analytics",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.workflows_repository = ecr.Repository(
            self,
            "WorkflowsImages",
            repository_name=f"getaudits-{stage}-workflows",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.media_repository = ecr.Repository(
            self,
            "MediaImages",
            repository_name=f"getaudits-{stage}-media",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.copilot_repository = ecr.Repository(
            self,
            "CopilotImages",
            repository_name=f"getaudits-{stage}-copilot",
            image_scan_on_push=True,
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=20)],
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.web_bucket = s3.Bucket(
            self,
            "WebBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.distribution = self._distribution(
            {
                "platform": platform_api_domain,
                "forms": forms_api_domain,
                "schedules": schedules_api_domain,
                "audits": audits_api_domain,
                "actions": actions_api_domain,
                "reports": reports_api_domain,
                "notifications": notifications_api_domain,
                "analytics": analytics_api_domain,
                "workflows": workflows_api_domain,
                "media": media_api_domain,
                "copilot": copilot_api_domain,
            }
        )

        self.user_pool, self.user_pool_client = self._cognito()

        CfnOutput(self, "WebBucketName", value=self.web_bucket.bucket_name)
        CfnOutput(self, "DistributionId", value=self.distribution.distribution_id)
        CfnOutput(self, "SiteUrl", value=f"https://{self.distribution.distribution_domain_name}")
        CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=self.user_pool_client.user_pool_client_id)
        CfnOutput(self, "ImageRepository", value=self.platform_repository.repository_name)
        CfnOutput(self, "FormsImageRepository", value=self.forms_repository.repository_name)
        CfnOutput(self, "SchedulesImageRepository", value=self.schedules_repository.repository_name)
        CfnOutput(self, "AuditsImageRepository", value=self.audits_repository.repository_name)
        CfnOutput(self, "ActionsImageRepository", value=self.actions_repository.repository_name)
        CfnOutput(self, "ReportsImageRepository", value=self.reports_repository.repository_name)
        CfnOutput(
            self,
            "NotificationsImageRepository",
            value=self.notifications_repository.repository_name,
        )
        CfnOutput(self, "AnalyticsImageRepository", value=self.analytics_repository.repository_name)
        CfnOutput(self, "WorkflowsImageRepository", value=self.workflows_repository.repository_name)
        CfnOutput(self, "MediaImageRepository", value=self.media_repository.repository_name)
        CfnOutput(self, "CopilotImageRepository", value=self.copilot_repository.repository_name)

    def _distribution(self, api_domains: dict[str, str | None]) -> cloudfront.Distribution:
        bucket_origin = origins.S3BucketOrigin.with_origin_access_control(self.web_bucket)
        spa = cloudfront.Function(
            self,
            "SpaRewrite",
            code=cloudfront.FunctionCode.from_inline(SPA_REWRITE),
            runtime=cloudfront.FunctionRuntime.JS_2_0,
        )
        # remotes.json changes on every release and rollback: never served from cache unchecked.
        manifest_policy = cloudfront.CachePolicy(
            self,
            "ManifestCachePolicy",
            min_ttl=Duration.seconds(0),
            default_ttl=Duration.seconds(0),
            max_ttl=Duration.seconds(60),
            enable_accept_encoding_gzip=True,
            enable_accept_encoding_brotli=True,
        )
        behaviours: dict[str, cloudfront.BehaviorOptions] = {
            "/remotes.json": cloudfront.BehaviorOptions(
                origin=bucket_origin,
                cache_policy=manifest_policy,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            ),
            # Versioned folders never change, so they cache for as long as CloudFront allows.
            "/remotes/*": cloudfront.BehaviorOptions(
                origin=bucket_origin,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            ),
        }
        # Each service API lives in its own stack, deployed after this one. Its domain is passed
        # back as context for a later base deploy (runbook): `<service>_api_domain`.
        for service, domain in api_domains.items():
            if not domain:
                continue
            behaviours[f"/api/{service}/*"] = cloudfront.BehaviorOptions(
                # Copilot streams answers from a function URL; the gap between two parts of an
                # answer may pass the 30 second default, so it waits the most CloudFront allows
                # without a quota increase (010 T10).
                origin=origins.HttpOrigin(
                    domain,
                    **({"read_timeout": Duration.seconds(60)} if service == "copilot" else {}),
                ),
                cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
            )
        return cloudfront.Distribution(
            self,
            "Distribution",
            default_root_object="index.html",
            default_behavior=cloudfront.BehaviorOptions(
                origin=bucket_origin,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                function_associations=[
                    cloudfront.FunctionAssociation(
                        function=spa, event_type=cloudfront.FunctionEventType.VIEWER_REQUEST
                    )
                ],
            ),
            additional_behaviors=behaviours,
        )

    def _cognito(self) -> tuple[cognito.UserPool, cognito.UserPoolClient]:
        user_pool = cognito.UserPool(
            self,
            "UserPool",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            # Access token customisation in the pre token trigger needs the Essentials plan
            # (plan R7: tier availability not verified; real check is AWS-only).
            feature_plan=cognito.FeaturePlan.ESSENTIALS,
            custom_attributes={"tenant_id": cognito.StringAttribute(mutable=False)},
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            # 002 T11 (FR-002-07): administrators invite people; the temporary password in the
            # invitation lasts 7 days, after which the invite is resent from the Users screen.
            password_policy=cognito.PasswordPolicy(temp_password_validity=Duration.days(7)),
            user_invitation=cognito.UserInvitationConfig(
                email_subject="You are invited to GetAudits",
                email_body=(
                    "You have been invited to GetAudits. Sign in with the email address "
                    "{username} and the temporary password {####}, then choose your own "
                    "password. The temporary password works for 7 days."
                ),
            ),
            removal_policy=RemovalPolicy.RETAIN,
        )
        pre_token = lambda_.Function(
            self,
            "PreTokenFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDAS / "pre_token")),
            timeout=Duration.seconds(5),
        )
        user_pool.add_trigger(
            cognito.UserPoolOperation.PRE_TOKEN_GENERATION_CONFIG,
            pre_token,
            cognito.LambdaVersion.V2_0,
        )
        # 009 T31 (plan A17): one function answers pre-authentication (each tenant's sign-in
        # methods) and the custom challenge (a mobile code sign-in finishes only with a one-time
        # proof the platform redeems). It asks the platform internal function, found by its fixed
        # name so this stack does not depend on the platform stack.
        platform_internal = f"getaudits-{self.stage}-platform-internal"
        sign_in = lambda_.Function(
            self,
            "SignInFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDAS / "sign_in")),
            # Cognito waits 5 seconds for a trigger and retries a timeout.
            timeout=Duration.seconds(5),
            environment={"GETAUDITS_PLATFORM_FUNCTION": platform_internal},
        )
        sign_in.add_to_role_policy(
            iam.PolicyStatement(
                actions=["lambda:InvokeFunction"],
                resources=[
                    f"arn:{self.partition}:lambda:{self.region}:{self.account}"
                    f":function:{platform_internal}"
                ],
            )
        )
        for operation in (
            cognito.UserPoolOperation.PRE_AUTHENTICATION,
            cognito.UserPoolOperation.DEFINE_AUTH_CHALLENGE,
            cognito.UserPoolOperation.CREATE_AUTH_CHALLENGE,
            cognito.UserPoolOperation.VERIFY_AUTH_CHALLENGE_RESPONSE,
        ):
            user_pool.add_trigger(operation, sign_in)
        site = f"https://{self.distribution.distribution_domain_name}"
        client = user_pool.add_client(
            "WebClient",
            generate_secret=False,
            # Custom auth is the mobile code sign-in the platform finishes (009 plan A17); a
            # browser that starts it alone cannot answer the challenge without a platform proof.
            # 013 T9: the admin password flow serves GetAudits' own sign-in page through the
            # platform; it needs AWS credentials, so the browser still has no password flow.
            auth_flows=cognito.AuthFlow(user_srp=False, custom=True, admin_user_password=True),
            # The platform answers the challenge at once; a proof lasts one minute.
            auth_session_validity=Duration.minutes(3),
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True, implicit_code_grant=False),
                # What the host asks for (web/host/src/auth/cognito.ts); the admin scope lets a
                # person change their own password through the platform (009 T29).
                scopes=[
                    cognito.OAuthScope.OPENID,
                    cognito.OAuthScope.EMAIL,
                    cognito.OAuthScope.PROFILE,
                    cognito.OAuthScope.COGNITO_ADMIN,
                ],
                # The host's callback and sign-out pages (009 T31: these were the site root).
                callback_urls=[f"{site}/auth/callback"],
                logout_urls=[f"{site}/login"],
            ),
            prevent_user_existence_errors=True,
        )
        user_pool.add_domain(
            "HostedUi",
            cognito_domain=cognito.CognitoDomainOptions(domain_prefix=f"getaudits-{self.stage}"),
        )
        return user_pool, client
