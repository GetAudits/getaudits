"""`platform` stack: the platform service of one stage (plan, AWS resources; FR-001-16, 20).

The API function (container image with the Lambda Web Adapter, from the base stack's image
repository) behind an HTTP API, the service's own RDS Proxy with the platform_app secret, the
migration function (same image, migration app as its command), and the pinned-connection alarm.

Database credentials reach the functions as CloudFormation secret references, resolved into
the function environment at deploy time (plan A28, pending: reading the secrets at run time
would need an AWS SDK in the image). The pipeline moves both functions to a new image tag
(plan A26); deploy this stack with the tag that is live (`-c platform_image_tag=<tag>`), or it
moves the functions back to the tag in the template.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, Fn, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_rds as rds
from aws_cdk import aws_secretsmanager as secretsmanager
from constructs import Construct

from stacks.base import BaseStack

API_PREFIX = "/api/platform"


class PlatformStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        stage: str,
        image_tag: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        name = f"getaudits-{stage}-platform"
        private = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS)

        # In the base stack, so the first image can be pushed before this stack is created.
        self.repository = base.platform_repository

        # Letters and digits only, so the password is safe inside a connection URL.
        self.app_secret = secretsmanager.Secret(
            self,
            "AppSecret",
            description="platform_app database role (set by the migration function)",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"username":"platform_app"}',  # noqa: S106 (user name only; password generated)
                generate_string_key="password",
                exclude_punctuation=True,
                password_length=32,
            ),
        )

        self.proxy = rds.DatabaseProxy(
            self,
            "Proxy",
            db_proxy_name=name,
            proxy_target=rds.ProxyTarget.from_cluster(base.database),
            secrets=[self.app_secret],
            vpc=base.vpc,
            vpc_subnets=private,
            require_tls=True,
            security_groups=[base.platform_proxy_group],
        )

        app_password = self.app_secret.secret_value_from_json("password").unsafe_unwrap()
        master_password = base.master_secret.secret_value_from_json("password").unsafe_unwrap()
        issuer = f"https://cognito-idp.{self.region}.amazonaws.com/{base.user_pool.user_pool_id}"

        self.api_function = lambda_.DockerImageFunction(
            self,
            "ApiFunction",
            function_name=f"{name}-api",
            code=lambda_.DockerImageCode.from_ecr(self.repository, tag_or_digest=image_tag),
            memory_size=1024,
            timeout=Duration.seconds(29),
            vpc=base.vpc,
            vpc_subnets=private,
            environment={
                "GETAUDITS_DATABASE_URL": (
                    f"postgresql://platform_app:{app_password}@{self.proxy.endpoint}:5432/"
                    "getaudits?sslmode=require"
                ),
                "GETAUDITS_REGION": self.region,
                "GETAUDITS_COGNITO_ISSUER": issuer,
                "GETAUDITS_COGNITO_CLIENT_ID": base.user_pool_client.user_pool_client_id,
                "GETAUDITS_JWKS_URL": f"{issuer}/.well-known/jwks.json",
                # 002 T11: the users API invites, disables and enables people (plan A11).
                "GETAUDITS_USER_POOL_ID": base.user_pool.user_pool_id,
                "GETAUDITS_IDENTITY": "cognito",
            },
        )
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
        self._allow_into(
            base.platform_proxy_group, self.api_function.connections, "Api", "platform api"
        )

        # Same image; the command runs the migration app, which the pipeline invokes before the
        # API moves to a new image (FR-001-20). Owner connection straight to the writer.
        self.migrate_function = lambda_.DockerImageFunction(
            self,
            "MigrateFunction",
            function_name=f"{name}-migrate",
            code=lambda_.DockerImageCode.from_ecr(
                self.repository,
                tag_or_digest=image_tag,
                cmd=[
                    "uvicorn",
                    "getaudits_platform.migrate_app:app",
                    "--host",
                    "0.0.0.0",  # noqa: S104 (inside the Lambda sandbox, for the Web Adapter)
                    "--port",
                    "8080",
                ],
            ),
            memory_size=512,
            timeout=Duration.minutes(5),
            vpc=base.vpc,
            vpc_subnets=private,
            environment={
                "GETAUDITS_MIGRATION_DATABASE_URL": (
                    f"postgresql://postgres:{master_password}@"
                    f"{base.database.cluster_endpoint.hostname}:5432/getaudits?sslmode=require"
                ),
                "GETAUDITS_APP_PASSWORD": app_password,
                "GETAUDITS_MIGRATIONS_DIR": "/app/migrations",
                "AWS_LWA_READINESS_CHECK_PATH": "/health",
            },
        )
        self._allow_into(
            base.database.connections.security_groups[0],
            self.migrate_function.connections,
            "Migrate",
            "platform migration",
        )

        self.http_api = apigw.HttpApi(self, "Api", api_name=name)
        self.http_api.add_routes(
            path=f"{API_PREFIX}/{{proxy+}}",
            methods=[apigw.HttpMethod.ANY],
            integration=integrations.HttpLambdaIntegration("Platform", self.api_function),
        )

        cloudwatch.Alarm(
            self,
            "PinnedConnections",
            alarm_description=(
                "Platform proxy connections pinned to a session (plan R3): look for session "
                "state outside a transaction, such as SET without LOCAL."
            ),
            metric=cloudwatch.Metric(
                namespace="AWS/RDS",
                metric_name="DatabaseConnectionsCurrentlySessionPinned",
                dimensions_map={"ProxyName": self.proxy.db_proxy_name},
                statistic="Maximum",
                period=Duration.minutes(5),
            ),
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )

        api_domain = Fn.select(2, Fn.split("/", self.http_api.api_endpoint))
        CfnOutput(self, "ApiDomain", value=api_domain)
        CfnOutput(self, "ApiFunctionName", value=self.api_function.function_name)
        CfnOutput(self, "MigrateFunctionName", value=self.migrate_function.function_name)

    def _allow_into(
        self, target: ec2.ISecurityGroup, source: ec2.Connections, construct_id: str, who: str
    ) -> None:
        """Port 5432 ingress on a base stack security group, owned by this stack.

        `allow_from` would put the rule in the base stack, which would then refer to this
        stack's security groups: a dependency cycle between the two stacks.
        """
        for i, group in enumerate(source.security_groups):
            ec2.CfnSecurityGroupIngress(
                self,
                f"{construct_id}Ingress{i}",
                group_id=target.security_group_id,
                source_security_group_id=group.security_group_id,
                ip_protocol="tcp",
                from_port=5432,
                to_port=5432,
                description=f"{who} to postgres",
            )
