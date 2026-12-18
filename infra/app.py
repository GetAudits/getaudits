"""GetAudits CDK app (plan, AWS resources). Synth only; deploys are run by the product owner.

    cdk synth -c stage=dev -c region=<region>        (or stage=pilot)

The region comes only from context, never a literal (plan A5). Optional context:
`platform_api_domain` adds the CloudFront behaviour for /api/platform/* once the platform
stack exists (runbook, T29).
"""

from __future__ import annotations

from collections.abc import Mapping

import aws_cdk as cdk
from stacks.base import BaseStack
from stacks.platform import PlatformStack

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
    image_tag = app.node.try_get_context("platform_image_tag")
    if not image_tag:
        raise ValueError(
            "context platform_image_tag is required: the platform image tag that is live "
            "(cdk synth -c platform_image_tag=<tag>)"
        )
    env = cdk.Environment(region=region)
    base = BaseStack(
        app,
        f"getaudits-{stage}-base",
        stage=stage,
        platform_api_domain=app.node.try_get_context("platform_api_domain"),
        env=env,
    )
    PlatformStack(
        app,
        f"getaudits-{stage}-platform",
        base=base,
        stage=stage,
        image_tag=image_tag,
        env=env,
    )
    cdk.Tags.of(app).add("project", "getaudits")
    cdk.Tags.of(app).add("stage", stage)
    return app


if __name__ == "__main__":
    build_app().synth()
