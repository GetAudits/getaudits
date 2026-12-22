"""Every function the dev Terraform makes from a service image is moved to the new image by that
service's deploy job (009 T27, read from the Terraform since the CDK app went, 013 T8).

A service's functions are the API and migration functions, a relay and an internal function when
the module turns them on, and one per entry of `queue_functions`, `sweepers` and
`http_functions` (each entry is `<name> = { module = ... }`). Each becomes the repository variable
`<SERVICE>_<NAME>_FUNCTION` (`cd/repo_vars.py`), which the deploy job must read and update.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVICES_TF = (ROOT / "deploy" / "terraform" / "dev" / "services.tf").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
SERVICES = sorted(
    p.name
    for p in (ROOT / "services").iterdir()
    if (p / "Dockerfile").exists() and not p.name.startswith("_")
)


def module_block(service: str) -> str:
    found = re.search(rf'^module "{service}" \{{\n(.*?)^\}}', SERVICES_TF, re.S | re.M)
    assert found, f"no module {service} in services.tf"
    return found.group(1)


def functions(service: str) -> set[str]:
    block = module_block(service)
    names = {"api", "migrate"}
    if re.search(r"^\s*relay\s*=\s*true", block, re.M):
        names.add("relay")
    if re.search(r"^\s*internal\s*=\s*true", block, re.M):
        names.add("internal")
    names |= set(re.findall(r"(\w+)\s*=\s*\{\s*module\s*=", block))
    return names


def deploy_job(service: str) -> str:
    found = re.search(rf"\n  deploy-{service}:\n(.*?)(?=\n\n  [a-z-]+:\n|\Z)", CI, re.S)
    assert found, f"no deploy-{service} job"
    return found.group(1)


def test_every_service_has_a_module() -> None:
    assert len(SERVICES) == 11
    for service in SERVICES:
        assert functions(service) >= {"api", "migrate"}


def test_the_parser_sees_the_platform_public_functions() -> None:
    assert {"public", "authorizer", "internal", "consumer"} <= functions("platform")


@pytest.mark.parametrize("service", SERVICES)
def test_the_deploy_job_moves_every_function(service: str) -> None:
    job = deploy_job(service)
    # What moves a function: one update line each, or a loop whose body updates "$fn".
    moves = [line for line in job.splitlines() if "update-function-code" in line]
    moves += [
        names
        for names, body in re.findall(r"for fn in ([^\n]*?); do\n(.*?)\n\s*done", job, re.S)
        if 'update-function-code --function-name "$fn"' in body
    ]
    for name in sorted(functions(service)):
        variable = f"{service.upper()}_{name.upper()}_FUNCTION"
        assert f"vars.{variable}" in job, f"{service} {name}"
        assert any(f'"${name.upper()}_FUNCTION"' in line for line in moves), f"{service} {name}"


RUNBOOK = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")


def test_the_runbook_names_the_functions_terraform_makes() -> None:
    """The variables table gives `getaudits-dev-<service>-<name>`, the service module's name."""
    rows = re.findall(r"^\| `([A-Z]+)_([A-Z_]+)_FUNCTION` \| `([^`]+)` \|", RUNBOOK, re.M)
    assert rows
    for service, name, value in rows:
        service, name = service.lower(), name.lower()
        if service in SERVICES and name in functions(service):
            assert value == f"getaudits-dev-{service}-{name}", value
