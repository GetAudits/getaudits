"""`schedules` stack: the schedules service of one stage (004 T15; plan AWS resources, A1).

Built from the shared ServiceStack, like forms. It adds the daily extension: a third function
from the same image runs the extend app (`getaudits_schedules.extend_app`), started by an
EventBridge rule at 02:00 UTC. The job connects as `schedules_app` through the proxy, like the
API; it learns which tenants are due from `schedules.tenants_to_extend` (migration 0004) and
extends each inside that tenant's own transaction. Two alarms watch it: function errors
(crashes, timeouts) and the app's own "extension failed" log line.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_events as eventbridge
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

from stacks.base import BaseStack
from stacks.events import EventsStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack


class SchedulesStack(ServiceStack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        events: EventsStack,
        stage: str,
        image_tag: str,
        **kwargs,
    ) -> None:
        super().__init__(
            scope,
            construct_id,
            base=base,
            stage=stage,
            service="schedules",
            image_tag=image_tag,
            repository=base.schedules_repository,
            proxy_group=base.schedules_proxy_group,
            api_environment={"GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url},
            **kwargs,
        )
        # Schedules consumes the audit events and publishes `occurrence.link_refused` (005 T17).
        self.add_relay(events.topic)
        self.add_consumer(events.queues["schedules"])
        # Occurrence counts and upcoming audits for the analytics service (007 T5, T22).
        self.add_internal()
        name = f"getaudits-{stage}-schedules"
        app_password = self.app_secret.secret_value_from_json("password").unsafe_unwrap()

        log_group = logs.LogGroup(
            self,
            "ExtendLogs",
            log_group_name=f"/aws/lambda/{name}-extend",
            retention=logs.RetentionDays.THREE_MONTHS,
        )
        self.extend_function = lambda_.DockerImageFunction(
            self,
            "ExtendFunction",
            function_name=f"{name}-extend",
            code=lambda_.DockerImageCode.from_ecr(
                self.repository,
                tag_or_digest=image_tag,
                cmd=[
                    "uvicorn",
                    "getaudits_schedules.extend_app:app",
                    "--host",
                    "0.0.0.0",  # noqa: S104 (inside the Lambda sandbox, for the Web Adapter)
                    "--port",
                    "8080",
                ],
            ),
            memory_size=512,
            timeout=Duration.minutes(15),
            vpc=base.vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            log_group=log_group,
            environment={
                "GETAUDITS_DATABASE_URL": (
                    f"postgresql://schedules_app:{app_password}@{self.proxy.endpoint}:5432/"
                    "getaudits?sslmode=require"
                ),
                "AWS_LWA_READINESS_CHECK_PATH": "/health",
            },
        )
        self._allow_into(
            base.schedules_proxy_group,
            self.extend_function.connections,
            "Extend",
            "schedules extend",
        )

        eventbridge.Rule(
            self,
            "DailyExtend",
            description="Extend schedules' occurrences to 90 days ahead (004 plan A1)",
            schedule=eventbridge.Schedule.cron(minute="0", hour="2"),
            targets=[targets.LambdaFunction(self.extend_function, retry_attempts=2)],
        )

        cloudwatch.Alarm(
            self,
            "ExtendErrors",
            alarm_description="The daily schedules extension crashed or timed out.",
            metric=self.extend_function.metric_errors(period=Duration.days(1), statistic="Sum"),
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        failures = logs.MetricFilter(
            self,
            "ExtendFailureFilter",
            log_group=log_group,
            filter_pattern=logs.FilterPattern.literal('"extension failed"'),
            metric_namespace="GetAudits/Schedules",
            metric_name="ExtendFailures",
            metric_value="1",
        )
        cloudwatch.Alarm(
            self,
            "ExtendFailures",
            alarm_description=(
                "The daily schedules extension answered 'extension failed'; see the function log."
            ),
            metric=failures.metric(period=Duration.days(1), statistic="Sum"),
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        CfnOutput(self, "ExtendFunctionName", value=self.extend_function.function_name)
