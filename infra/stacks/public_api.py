"""`public-api` stack: the public API v1 of one stage (feature 011 T10; plan A4 to A6, A15; plan
AWS resources). Synth only.

- A regional REST API with `/v1` routes for each service's public function. The API key source
  is `AUTHORIZER`, so the usage plan counts requests by the key the authorizer names and the
  secret never reaches the gateway (plan A6). Every method needs a key.
- A REQUEST authorizer: the platform image running `authorizer_main:app`, result caching off so
  a revoked key is refused on its next request (plan A5). A refused key is a Deny, which the
  gateway answers as 403; the gateway responses here turn it and a missing key into 401 with
  the GetAudits error shape, and throttling into 429.
- One function per service from that service's image running `public_main:app`, as the
  service's `<service>_app` role through its own RDS Proxy. Actions calls the platform internal
  function; schedules calls the platform and audits ones (plan A15); analytics calls schedules.
- The default usage plan `getaudits-<stage>-public` (10 per second, burst 20, 100,000 a day).
  The platform finds it by that name to add new keys, so the platform stack needs no reference
  to this one.
- Access logs, a 5xx alarm on the API and throttle alarms on the functions.

The functions are created here, not in the service stacks, so every reference points from this
stack to the others. The pipeline moves them to each new image with the service's own deploy.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigateway as apigateway
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

from stacks.base import BaseStack
from stacks.platform import PlatformStack
from stacks.service import ServiceStack

# The public paths each service answers (the authorizer's SERVICE_PATHS, plan A4).
PATHS: dict[str, tuple[str, ...]] = {
    "platform": ("locations", "users", "departments"),
    "audits": ("audits",),
    "actions": ("actions",),
    "schedules": ("schedules", "occurrences"),
    "analytics": ("reporting",),
}
RATE, BURST, PER_DAY = 10, 20, 100_000
# Gateway refusals in the GetAudits error shape (plan A5). A Deny carries its reason
# (missing_key, invalid_key, key_revoked, key_expired, tenant_inactive) as the code.
GATEWAY_RESPONSES = (
    ("Denied", "ACCESS_DENIED", "401", "$context.authorizer.reason", "The API key is not valid"),
    ("NoKey", "UNAUTHORIZED", "401", "missing_key", "Send the key as Authorization: Bearer"),
    ("Throttled", "THROTTLED", "429", "rate_limited", "Too many requests; retry later"),
    ("Quota", "QUOTA_EXCEEDED", "429", "quota_exceeded", "The daily request quota is used up"),
    ("ServerError", "DEFAULT_5_XX", "502", "unavailable", "The API could not answer; retry later"),
)

# Seconds a client waits after a 429 (FR-011-05, AC-011-06). API Gateway cannot compute the time
# to the next quota period, so a used-up daily quota says one hour; the rate limit refills within
# a second.
RETRY_AFTER = {"THROTTLED": "1", "QUOTA_EXCEEDED": "3600"}


def usage_plan_name(stage: str) -> str:
    return f"getaudits-{stage}-public"


def _error(code: str, message: str) -> dict[str, str]:
    """A gateway response body in the GetAudits error shape."""
    return {
        "application/json": (
            '{"error": {"code": "' + code + '", "message": "' + message + '",'
            ' "details": null, "requestId": "$context.requestId"}}'
        )
    }


class PublicApiStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        base: BaseStack,
        platform: PlatformStack,
        services: dict[str, ServiceStack],
        stage: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self._base = base
        self._name = f"getaudits-{stage}-public"
        issuer = f"https://cognito-idp.{self.region}.amazonaws.com/{base.user_pool.user_pool_id}"
        self._common = {
            "GETAUDITS_REGION": self.region,
            "GETAUDITS_COGNITO_ISSUER": issuer,
            "GETAUDITS_COGNITO_CLIENT_ID": base.user_pool_client.user_pool_client_id,
            "GETAUDITS_JWKS_URL": f"{issuer}/.well-known/jwks.json",
            "GETAUDITS_ACCESS_JWKS_URL": platform.access_keys_url,
        }

        # The authorizer signs a short access grant for the service a request is for.
        self.authorizer_function = self._function(
            platform,
            "Authorizer",
            "authorizer",
            "authorizer_main",
            {
                "GETAUDITS_ACCESS_SIGNER": "kms",
                "GETAUDITS_ACCESS_KMS_KEY_ID": platform.grant_key.key_id,
                "AWS_LWA_PASS_THROUGH_PATH": "/events",
                "AWS_LWA_READINESS_CHECK_PATH": "/health",
            },
        )
        self.authorizer_function.add_to_role_policy(
            iam.PolicyStatement(actions=["kms:Sign"], resources=[platform.grant_key.key_arn])
        )

        self.functions: dict[str, lambda_.DockerImageFunction] = {}
        for service, stack in services.items():
            self.functions[service] = self._function(
                stack, f"{service.capitalize()}Public", f"{service}-public", "public_main", {}
            )
        # People the users routes invite, disable and enable (002 plan A11), on this pool only.
        users = self.functions["platform"]
        users.add_environment("GETAUDITS_USER_POOL_ID", base.user_pool.user_pool_id)
        users.add_environment("GETAUDITS_IDENTITY", "cognito")
        users.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:AdminCreateUser",
                    "cognito-idp:AdminDisableUser",
                    "cognito-idp:AdminEnableUser",
                ],
                resources=[base.user_pool.user_pool_arn],
            )
        )
        ServiceStack.use_internal(
            platform.internal_function,
            "GETAUDITS_PLATFORM_FUNCTION",
            [self.functions["actions"], self.functions["schedules"]],
        )
        ServiceStack.use_internal(
            services["audits"].internal_function,
            "GETAUDITS_AUDITS_FUNCTION",
            [self.functions["schedules"]],
        )
        ServiceStack.use_internal(
            services["schedules"].internal_function,
            "GETAUDITS_SCHEDULES_FUNCTION",
            [self.functions["analytics"]],
        )

        access_logs = logs.LogGroup(
            self,
            "AccessLogs",
            log_group_name=f"/getaudits/{stage}/public-api",
            retention=logs.RetentionDays.ONE_YEAR,
        )
        self.api = apigateway.RestApi(
            self,
            "Api",
            rest_api_name=self._name,
            description=f"GetAudits public API v1 ({stage})",
            endpoint_types=[apigateway.EndpointType.REGIONAL],
            api_key_source_type=apigateway.ApiKeySourceType.AUTHORIZER,
            cloud_watch_role=True,
            cloud_watch_role_removal_policy=RemovalPolicy.RETAIN,
            deploy_options=apigateway.StageOptions(
                stage_name="api",
                access_log_destination=apigateway.LogGroupLogDestination(access_logs),
                access_log_format=apigateway.AccessLogFormat.json_with_standard_fields(
                    caller=False,
                    http_method=True,
                    ip=True,
                    protocol=True,
                    request_time=True,
                    resource_path=True,
                    response_length=True,
                    status=True,
                    user=False,
                ),
                logging_level=apigateway.MethodLoggingLevel.ERROR,
                data_trace_enabled=False,
                metrics_enabled=True,
            ),
        )
        authorizer = apigateway.RequestAuthorizer(
            self,
            "KeyAuthorizer",
            authorizer_name=f"{self._name}-keys",
            handler=self.authorizer_function,
            identity_sources=[apigateway.IdentitySource.header("Authorization")],
            results_cache_ttl=Duration.seconds(0),
        )
        method = {
            "authorizer": authorizer,
            "authorization_type": apigateway.AuthorizationType.CUSTOM,
            "api_key_required": True,
        }
        v1 = self.api.root.add_resource("v1")
        for service, segments in PATHS.items():
            integration = apigateway.LambdaIntegration(self.functions[service])
            for segment in segments:
                resource = v1.add_resource(segment)
                if service != "analytics":  # `/v1/reporting` itself is not a route
                    resource.add_method("ANY", integration, **method)
                resource.add_resource("{proxy+}").add_method("ANY", integration, **method)
        # The reference is public: developers read it before they have a key (FR-011-11).
        v1.add_resource("openapi.json").add_method(
            "GET",
            apigateway.LambdaIntegration(self.functions["platform"]),
            authorization_type=apigateway.AuthorizationType.NONE,
            api_key_required=False,
        )

        for name, kind, status, code, message in GATEWAY_RESPONSES:
            self.api.add_gateway_response(
                f"{name}Response",
                type=getattr(apigateway.ResponseType, kind),
                status_code=status,
                templates=_error(code, message),
                response_headers=(
                    {"Retry-After": f"'{RETRY_AFTER[kind]}'"} if kind in RETRY_AFTER else None
                ),
            )

        self.usage_plan = self.api.add_usage_plan(
            "DefaultPlan",
            name=usage_plan_name(stage),
            description="Default limits for every public API key (011 plan A6)",
            throttle=apigateway.ThrottleSettings(rate_limit=RATE, burst_limit=BURST),
            quota=apigateway.QuotaSettings(limit=PER_DAY, period=apigateway.Period.DAY),
            api_stages=[
                apigateway.UsagePlanPerApiStage(api=self.api, stage=self.api.deployment_stage)
            ],
        )

        cloudwatch.Alarm(
            self,
            "ServerErrors",
            alarm_description="The public API answered with 5xx errors; see the access log.",
            metric=self.api.metric_server_error(period=Duration.minutes(5), statistic="Sum"),
            threshold=5,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        for name, function in (
            ("Authorizer", self.authorizer_function),
            *((s.capitalize(), f) for s, f in self.functions.items()),
        ):
            cloudwatch.Alarm(
                self,
                f"{name}Throttles",
                alarm_description=(
                    f"The public API {name.lower()} function was throttled by Lambda; callers"
                    " got errors. Raise its concurrency or look for a burst of requests."
                ),
                metric=function.metric_throttles(period=Duration.minutes(5), statistic="Sum"),
                threshold=0,
                evaluation_periods=1,
                comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
                treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            )

        CfnOutput(self, "ApiUrl", value=self.api.url)
        CfnOutput(self, "UsagePlanName", value=usage_plan_name(stage))
        CfnOutput(self, "AuthorizerFunctionName", value=self.authorizer_function.function_name)
        for service, function in self.functions.items():
            CfnOutput(
                self, f"{service.capitalize()}PublicFunctionName", value=function.function_name
            )

    def _function(
        self,
        service: ServiceStack,
        construct_id: str,
        suffix: str,
        module: str,
        environment: dict[str, str],
    ) -> lambda_.DockerImageFunction:
        """A function from the service's image running one of its apps behind the Web Adapter,
        as the service's app role through its proxy."""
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
                service.repository,
                tag_or_digest=service.image_tag,
                cmd=[
                    "uvicorn",
                    f"getaudits_{service.service}.{module}:app",
                    "--host",
                    "0.0.0.0",  # noqa: S104 (inside the Lambda sandbox, for the Web Adapter)
                    "--port",
                    "8080",
                ],
            ),
            memory_size=1024,
            timeout=Duration.seconds(29),
            vpc=self._base.vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            log_group=log_group,
            environment={
                "GETAUDITS_DATABASE_URL": service.app_database_url(),
                **self._common,
                **environment,
            },
        )
        for i, group in enumerate(function.connections.security_groups):
            ec2.CfnSecurityGroupIngress(
                self,
                f"{construct_id}Ingress{i}",
                group_id=service.proxy_group.security_group_id,
                source_security_group_id=group.security_group_id,
                ip_protocol="tcp",
                from_port=5432,
                to_port=5432,
                description=f"{service.service} public {suffix} to postgres",
            )
        return function
