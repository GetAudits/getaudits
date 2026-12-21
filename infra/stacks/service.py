"""`ServiceStack`: one module service of one stage (003 plan A11; FR-001-16, 20).

The API function (container image with the Lambda Web Adapter, from the base stack's image
repository for this service) behind an HTTP API that routes `/api/<service>/*`, the service's own
RDS Proxy with its `<service>_app` secret, the migration function (same image, the service's
migration app as its command), and the pinned-connection alarm. The platform and forms stacks
are built from it; each adds only what is its own (Cognito admin calls, the grant signing key).

Database credentials reach the functions as CloudFormation secret references, resolved into
the function environment at deploy time (001 plan A28). The pipeline moves both functions to a
new image tag (001 plan A26); deploy a service stack with the tag that is live
(`-c <service>_image_tag=<tag>`), or it moves the functions back to the tag in the template.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, Fn, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecr as ecr
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_lambda_event_sources as event_sources
from aws_cdk import aws_logs as logs
from aws_cdk import aws_rds as rds
from aws_cdk import aws_secretsmanager as secretsmanager
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from stacks.base import BaseStack
from stacks.email import EmailStack
from stacks.events import CONSUMER_TIMEOUT

# A streamed API (copilot, 010 T10): long enough for a model to draft a checklist.
STREAM_TIMEOUT = Duration.minutes(5)


class ServiceStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        stage: str,
        service: str,
        image_tag: str,
        repository: ecr.IRepository,
        proxy_group: ec2.ISecurityGroup,
        api_environment: dict[str, str] | None = None,
        streaming: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self.service = service
        name = f"getaudits-{stage}-{service}"
        role = f"{service}_app"
        package = f"getaudits_{service}"
        private = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS)
        self._base = base
        self._name = name
        self._package = package
        self._image_tag = image_tag
        self._proxy_group = proxy_group
        # For the public-api stack, which runs this service's image as its public function.
        self.image_tag = image_tag
        self.proxy_group = proxy_group

        # In the base stack, so the first image can be pushed before this stack is created.
        self.repository = repository

        # Letters and digits only, so the password is safe inside a connection URL.
        self.app_secret = secretsmanager.Secret(
            self,
            "AppSecret",
            description=f"{role} database role (set by the migration function)",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template=f'{{"username":"{role}"}}',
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
            security_groups=[proxy_group],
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
            # An HTTP API waits 30 seconds at most; a streamed API answers through its function
            # URL, where a model's answer may take minutes (010 T10).
            timeout=STREAM_TIMEOUT if streaming else Duration.seconds(29),
            vpc=base.vpc,
            vpc_subnets=private,
            environment={
                **({"AWS_LWA_INVOKE_MODE": "response_stream"} if streaming else {}),
                "GETAUDITS_DATABASE_URL": (
                    f"postgresql://{role}:{app_password}@{self.proxy.endpoint}:5432/"
                    "getaudits?sslmode=require"
                ),
                "GETAUDITS_REGION": self.region,
                "GETAUDITS_COGNITO_ISSUER": issuer,
                "GETAUDITS_COGNITO_CLIENT_ID": base.user_pool_client.user_pool_client_id,
                "GETAUDITS_JWKS_URL": f"{issuer}/.well-known/jwks.json",
                **(api_environment or {}),
            },
        )
        self._allow_into(proxy_group, self.api_function.connections, "Api", f"{service} api")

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
                    f"{package}.migrate_app:app",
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
            f"{service} migration",
        )

        if streaming:
            # 010 T10: the response streams through a function URL (an HTTP API buffers the
            # whole response); the app checks every token itself, as behind the HTTP API.
            self.http_api = None
            self.function_url = self.api_function.add_function_url(
                auth_type=lambda_.FunctionUrlAuthType.NONE,
                invoke_mode=lambda_.InvokeMode.RESPONSE_STREAM,
            )
            api_endpoint = self.function_url.url
        else:
            self.http_api = apigw.HttpApi(self, "Api", api_name=name)
            self.http_api.add_routes(
                path=f"/api/{service}/{{proxy+}}",
                methods=[apigw.HttpMethod.ANY],
                integration=integrations.HttpLambdaIntegration(
                    service.capitalize(), self.api_function
                ),
            )
            api_endpoint = self.http_api.api_endpoint

        cloudwatch.Alarm(
            self,
            "PinnedConnections",
            alarm_description=(
                f"{service.capitalize()} proxy connections pinned to a session (001 plan R3): "
                "look for session state outside a transaction, such as SET without LOCAL."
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

        api_domain = Fn.select(2, Fn.split("/", api_endpoint))
        CfnOutput(self, "ApiDomain", value=api_domain)
        CfnOutput(self, "ApiFunctionName", value=self.api_function.function_name)
        CfnOutput(self, "MigrateFunctionName", value=self.migrate_function.function_name)

    def app_database_url(self) -> str:
        """The `<service>_app` connection URL through this service's proxy."""
        return self._app_database_url()

    def _app_database_url(self) -> str:
        password = self.app_secret.secret_value_from_json("password").unsafe_unwrap()
        return (
            f"postgresql://{self.service}_app:{password}@{self.proxy.endpoint}:5432/"
            "getaudits?sslmode=require"
        )

    def _event_function(
        self,
        construct_id: str,
        suffix: str,
        module: str,
        environment: dict[str, str],
        *,
        alarm: str | None = None,
    ) -> lambda_.DockerImageFunction:
        """A function from the service image running one of its event apps behind the Web
        Adapter; non-HTTP invocations (EventBridge, SQS) are posted to `/events` (plan A3, A4)."""
        log_group = logs.LogGroup(
            self,
            f"{construct_id}Logs",
            log_group_name=f"/aws/lambda/{self._name}-{suffix}",
            retention=logs.RetentionDays.THREE_MONTHS,
        )
        function = lambda_.DockerImageFunction(
            self,
            f"{construct_id}Function",
            function_name=f"{self._name}-{suffix}",
            code=lambda_.DockerImageCode.from_ecr(
                self.repository,
                tag_or_digest=self._image_tag,
                cmd=[
                    "uvicorn",
                    f"{self._package}.{module}:app",
                    "--host",
                    "0.0.0.0",  # noqa: S104 (inside the Lambda sandbox, for the Web Adapter)
                    "--port",
                    "8080",
                ],
            ),
            memory_size=512,
            timeout=CONSUMER_TIMEOUT,
            vpc=self._base.vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            log_group=log_group,
            environment={
                "GETAUDITS_DATABASE_URL": self._app_database_url(),
                "AWS_LWA_READINESS_CHECK_PATH": "/health",
                "AWS_LWA_PASS_THROUGH_PATH": "/events",
                **environment,
            },
        )
        self._allow_into(
            self._proxy_group, function.connections, construct_id, f"{self.service} {suffix}"
        )
        cloudwatch.Alarm(
            self,
            f"{construct_id}Errors",
            alarm_description=(
                f"The {self.service} {suffix} function failed; see its log. "
                + (alarm or "Events wait in the outbox or the queue meanwhile, so none are lost.")
            ),
            metric=function.metric_errors(period=Duration.minutes(15), statistic="Sum"),
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        CfnOutput(self, f"{construct_id}FunctionName", value=function.function_name)
        return function

    def add_relay(self, topic: sns.ITopic) -> lambda_.DockerImageFunction:
        """Publishes the service's outbox to the events topic every minute (plan A3)."""
        self.relay_function = self._event_function(
            "Relay", "relay", "relay_app", {"GETAUDITS_EVENTS_TOPIC_ARN": topic.topic_arn}
        )
        topic.grant_publish(self.relay_function)
        events.Rule(
            self,
            "RelaySchedule",
            description=f"Publish {self.service} outbox events (005 plan A3)",
            schedule=events.Schedule.rate(Duration.minutes(1)),
            targets=[targets.LambdaFunction(self.relay_function, retry_attempts=0)],
        )
        return self.relay_function

    def add_consumer(self, queue: sqs.IQueue) -> lambda_.DockerImageFunction:
        """Applies the events routed to this service, ten at a time; a failed one is retried
        alone and moves to the dead-letter queue after five tries (plan A4)."""
        self.consumer_function = self._event_function("Consumer", "consumer", "consumer_app", {})
        self.consumer_function.add_event_source(
            event_sources.SqsEventSource(queue, batch_size=10, report_batch_item_failures=True)
        )
        return self.consumer_function

    def add_internal(self) -> lambda_.DockerImageFunction:
        """The service's internal function: other services invoke it with the Lambda API, never
        over HTTP, and only those granted `lambda:InvokeFunction` (006 plan A3, A4)."""
        self.internal_function = self._event_function(
            "Internal",
            "internal",
            "internal_app",
            {"AWS_LWA_PASS_THROUGH_PATH": "/invoke"},
            alarm="Callers get an error and retry, or report the failure.",
        )
        return self.internal_function

    def add_sweeper(
        self,
        suffix: str,
        module: str,
        environment: dict[str, str] | None = None,
        *,
        minutes: int = 15,
    ) -> lambda_.DockerImageFunction:
        """A function from the service image that EventBridge starts every `minutes` (15 by
        default, 006 plan A13; webhooks every minute, 009 plan A15); a missed run is caught up by
        the next, so there are no retries."""
        construct_id = suffix.capitalize()
        gap = {1: "a minute", 1440: "a day"}.get(minutes, f"{minutes} minutes")
        function = self._event_function(
            construct_id,
            suffix,
            module,
            environment or {},
            alarm=f"The next run, {gap} later, picks up what this one missed.",
        )
        events.Rule(
            self,
            f"{construct_id}Schedule",
            description=f"Run the {self.service} {suffix} every {gap.removeprefix('a ')}",
            schedule=events.Schedule.rate(Duration.minutes(minutes)),
            targets=[targets.LambdaFunction(function, retry_attempts=0)],
        )
        return function

    @staticmethod
    def use_internal(
        owner: lambda_.IFunction, setting: str, callers: list[lambda_.Function]
    ) -> None:
        """Let `callers` invoke another service's internal function, named by `setting`."""
        for caller in callers:
            caller.add_environment(setting, owner.function_name)
            owner.grant_invoke(caller)

    def use_email(self, email: EmailStack, senders: list[lambda_.Function]) -> None:
        """Email settings and `ses:SendEmail` from the one sender only (006 plan A19). Without a
        sender (context `email_sender` unset) the services run with email not configured."""
        if not email.sender:
            return
        statement = iam.PolicyStatement(
            actions=["ses:SendEmail"],
            resources=[email.identity_arn, email.configuration_set_arn],
            conditions={"StringEquals": {"ses:FromAddress": email.sender}},
        )
        for sender in senders:
            sender.add_environment("GETAUDITS_SES_SENDER", email.sender)
            sender.add_environment("GETAUDITS_SES_CONFIGURATION_SET", email.configuration_set_name)
            sender.add_to_role_policy(statement)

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
