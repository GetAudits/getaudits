"""009 T27: every function a service stack creates from the service image is moved to the new
image by that service's deploy job, so no function is left on an old image after a release.
Synth only, never deployed."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from app import build_app
from aws_cdk import assertions
from tests.test_006_wiring import CONTEXT

CI = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(
    encoding="utf-8"
)
SERVICES = [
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
]


@pytest.fixture(scope="module")
def app():
    return build_app(CONTEXT)


def deploy_job(service: str) -> str:
    found = re.search(rf"\n  deploy-{service}:\n(.*?)(?=\n\n  [a-z-]+:\n|\Z)", CI, re.S)
    assert found, f"no deploy-{service} job"
    return found.group(1)


@pytest.mark.parametrize("service", SERVICES)
def test_the_deploy_job_moves_every_function_of_the_stack(app, service: str) -> None:
    template = assertions.Template.from_stack(app.node.find_child(f"getaudits-dev-{service}"))
    prefix = f"getaudits-dev-{service}-"
    made = {
        props["FunctionName"].removeprefix(prefix).upper()
        for props in (
            r["Properties"] for r in template.find_resources("AWS::Lambda::Function").values()
        )
        if isinstance(props.get("FunctionName"), str) and props["FunctionName"].startswith(prefix)
    }
    job = deploy_job(service)
    # What moves a function: one update line each, or a loop whose body updates "$fn".
    moves = [line for line in job.splitlines() if "update-function-code" in line]
    moves += [
        names
        for names, body in re.findall(r"for fn in ([^\n]*?); do\n(.*?)\n\s*done", job, re.S)
        if 'update-function-code --function-name "$fn"' in body
    ]
    for name in made:
        assert f"vars.{service.upper()}_{name}_FUNCTION" in job, f"{service} {name.lower()}"
        assert any(f'"${name}_FUNCTION"' in line for line in moves), f"{service} {name.lower()}"
