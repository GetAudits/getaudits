"""GetAudits CDK app (plan, AWS resources). Synth only; deploys are run by the product owner.

    cdk synth -c stage=dev -c region=<region>        (or stage=pilot)

The region comes only from context, never a literal (plan A5). Optional context:
`platform_api_domain`, `forms_api_domain`, `schedules_api_domain`, `audits_api_domain`,
`actions_api_domain`, `reports_api_domain`, `notifications_api_domain`, `analytics_api_domain`,
`workflows_api_domain`, `media_api_domain` and `copilot_api_domain` add the CloudFront
behaviours for /api/<service>/* once those stacks exist (runbook). Each service stack needs the
image tag that is live: `platform_image_tag`, `forms_image_tag`, `schedules_image_tag`,
`audits_image_tag`, `actions_image_tag`, `reports_image_tag`, `notifications_image_tag`,
`analytics_image_tag`, `workflows_image_tag`, `media_image_tag`, `copilot_image_tag`.
`ai_region` (where Copilot's model runs; default the stage's region), `ai_model` and
`ai_monthly_tokens` set the copilot service's model settings (010 T10).
`sms_enabled` ("true" once the runbook's SMS steps are done) with `sms_sender_id`,
`sms_entity_id`, `sms_template_id` and `sms_verify_template_id` lets the platform send mobile
codes (009 T31).
`email_sender` (an address the product owner controls) adds the SES identity; without it email
is not configured (006 T28). `support_email` is where new template requests are emailed (008
T11); without it requests are saved and no email is sent.
"""

from __future__ import annotations

from collections.abc import Mapping

import aws_cdk as cdk
from stacks.actions import ActionsStack
from stacks.analytics import AnalyticsStack
from stacks.audits import AuditsStack
from stacks.base import BaseStack
from stacks.copilot import CopilotStack
from stacks.email import EmailStack
from stacks.events import EventsStack
from stacks.forms import FormsStack
from stacks.media import MediaStack
from stacks.notifications import NotificationsStack
from stacks.platform import PlatformStack
from stacks.public_api import PublicApiStack
from stacks.reports import ReportsStack
from stacks.schedules import SchedulesStack
from stacks.workflows import WorkflowsStack

STAGES = ("dev", "pilot")


def build_app(context: Mapping[str, str] | None = None) -> cdk.App:
    """Build the app. `context` is for tests; `cdk synth` passes context with -c."""
    app = cdk.App(context=dict(context) if context is not None else None)
    stage = app.node.try_get_context("stage")
    region = app.node.try_get_context("region")
    if stage not in STAGES:
        raise ValueError(f"context stage must be one of {', '.join(STAGES)}, got {stage!r}")
    if not region:
        raise ValueError("context region is required (cdk synth -c region=<region>)")
    tags = {}
    services = (
        "platform",
        "forms",
        "schedules",
        "audits",
        "actions",
        "reports",
        "notifications",
        "analytics",
        "workflows",
        "media",
        "copilot",
    )
    for service in services:
        tag = app.node.try_get_context(f"{service}_image_tag")
        if not tag:
            raise ValueError(
                f"context {service}_image_tag is required: the {service} image tag that is live "
                f"(cdk synth -c {service}_image_tag=<tag>)"
            )
        tags[service] = tag
    env = cdk.Environment(region=region)
    base = BaseStack(
        app,
        f"getaudits-{stage}-base",
        stage=stage,
        platform_api_domain=app.node.try_get_context("platform_api_domain"),
        forms_api_domain=app.node.try_get_context("forms_api_domain"),
        schedules_api_domain=app.node.try_get_context("schedules_api_domain"),
        audits_api_domain=app.node.try_get_context("audits_api_domain"),
        actions_api_domain=app.node.try_get_context("actions_api_domain"),
        reports_api_domain=app.node.try_get_context("reports_api_domain"),
        notifications_api_domain=app.node.try_get_context("notifications_api_domain"),
        analytics_api_domain=app.node.try_get_context("analytics_api_domain"),
        workflows_api_domain=app.node.try_get_context("workflows_api_domain"),
        media_api_domain=app.node.try_get_context("media_api_domain"),
        copilot_api_domain=app.node.try_get_context("copilot_api_domain"),
        env=env,
    )
    events = EventsStack(app, f"getaudits-{stage}-events", stage=stage, env=env)
    platform = PlatformStack(
        app,
        f"getaudits-{stage}-platform",
        base=base,
        stage=stage,
        image_tag=tags["platform"],
        events=events,
        sms={
            key: app.node.try_get_context(f"sms_{key}") or ""
            for key in ("enabled", "sender_id", "entity_id", "template_id", "verify_template_id")
        },
        env=env,
    )
    email = EmailStack(
        app,
        f"getaudits-{stage}-email",
        stage=stage,
        sender=app.node.try_get_context("email_sender"),
        env=env,
    )
    forms = FormsStack(
        app,
        f"getaudits-{stage}-forms",
        base=base,
        platform=platform,
        events=events,
        email=email,
        stage=stage,
        image_tag=tags["forms"],
        support_email=app.node.try_get_context("support_email"),
        env=env,
    )
    schedules = SchedulesStack(
        app,
        f"getaudits-{stage}-schedules",
        base=base,
        platform=platform,
        events=events,
        stage=stage,
        image_tag=tags["schedules"],
        env=env,
    )
    audits = AuditsStack(
        app,
        f"getaudits-{stage}-audits",
        base=base,
        platform=platform,
        events=events,
        stage=stage,
        image_tag=tags["audits"],
        env=env,
    )
    actions = ActionsStack(
        app,
        f"getaudits-{stage}-actions",
        base=base,
        platform=platform,
        events=events,
        email=email,
        stage=stage,
        image_tag=tags["actions"],
        env=env,
    )
    ReportsStack(
        app,
        f"getaudits-{stage}-reports",
        base=base,
        platform=platform,
        audits=audits,
        events=events,
        stage=stage,
        image_tag=tags["reports"],
        env=env,
    )
    NotificationsStack(
        app,
        f"getaudits-{stage}-notifications",
        base=base,
        platform=platform,
        events=events,
        email=email,
        stage=stage,
        image_tag=tags["notifications"],
        env=env,
    )
    analytics = AnalyticsStack(
        app,
        f"getaudits-{stage}-analytics",
        base=base,
        platform=platform,
        audits=audits,
        schedules=schedules,
        actions=actions,
        forms=forms,
        events=events,
        stage=stage,
        image_tag=tags["analytics"],
        env=env,
    )
    # Workflows and approvals (009 T6).
    WorkflowsStack(
        app,
        f"getaudits-{stage}-workflows",
        base=base,
        platform=platform,
        events=events,
        stage=stage,
        image_tag=tags["workflows"],
        env=env,
    )
    # The media gallery and media reports (009 T10).
    MediaStack(
        app,
        f"getaudits-{stage}-media",
        base=base,
        platform=platform,
        audits=audits,
        actions=actions,
        events=events,
        stage=stage,
        image_tag=tags["media"],
        env=env,
    )
    # Copilot on Amazon Bedrock (010 T10).
    CopilotStack(
        app,
        f"getaudits-{stage}-copilot",
        base=base,
        platform=platform,
        analytics=analytics,
        events=events,
        stage=stage,
        image_tag=tags["copilot"],
        ai_region=app.node.try_get_context("ai_region"),
        ai_model=app.node.try_get_context("ai_model"),
        ai_monthly_tokens=app.node.try_get_context("ai_monthly_tokens"),
        env=env,
    )
    # Public API v1 (011 T10): its own REST API, authorizer and a function per service.
    PublicApiStack(
        app,
        f"getaudits-{stage}-public-api",
        base=base,
        platform=platform,
        services={
            "platform": platform,
            "audits": audits,
            "actions": actions,
            "schedules": schedules,
            "analytics": analytics,
        },
        stage=stage,
        env=env,
    )
    cdk.Tags.of(app).add("project", "getaudits")
    cdk.Tags.of(app).add("stage", stage)
    return app


if __name__ == "__main__":
    build_app().synth()
