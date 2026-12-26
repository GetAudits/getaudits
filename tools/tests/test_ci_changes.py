"""CI change detection: which parts of the DAG in ci.yml a change set needs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "ci_changes.py"
_spec = importlib.util.spec_from_file_location("ci_changes", TOOL)
assert _spec is not None and _spec.loader is not None
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def on(paths: list[str]) -> set[str]:
    return {area for area, needed in cc.areas(paths).items() if needed}


def test_docs_only_change_runs_nothing_but_the_always_jobs() -> None:
    assert on(["specs/features/002-configuration-access/tasks.md", "README.md"]) == set()


def test_platform_change_runs_platform_and_e2e_only() -> None:
    assert on(["services/platform/src/getaudits_platform/routes/users.py"]) == {"platform", "e2e"}


def test_forms_service_change_runs_forms_and_e2e_only() -> None:
    """003 T4: the forms service is its own area."""
    assert on(["services/forms/src/getaudits_forms/app.py"]) == {"forms", "e2e"}


def test_forms_image_builds_only_when_its_recipe_changes() -> None:
    assert "forms_image" in on(["services/forms/Dockerfile"])
    assert "forms_image" not in on(["services/forms/src/getaudits_forms/app.py"])


def test_schedules_service_change_runs_schedules_and_e2e_only() -> None:
    """004 T4: the schedules service is its own area; T15 adds it to the end to end tests."""
    assert on(["services/schedules/src/getaudits_schedules/app.py"]) == {"schedules", "e2e"}


def test_actions_service_change_runs_the_actions_job() -> None:
    """006 T5: the actions service is its own area; since T7 its consumer runs in the e2e stack."""
    assert on(["services/actions/src/getaudits_actions/app.py"]) == {"actions", "e2e"}
    assert "actions_image" in on(["services/actions/Dockerfile"])
    assert "actions" in on(["services/shared/src/getaudits_shared/access_grant.py"])


def test_audits_service_change_runs_the_audits_job() -> None:
    """005 T5: the audits service is its own area; T18 adds it to e2e."""
    assert on(["services/audits/src/getaudits_audits/app.py"]) == {"audits", "e2e"}
    assert "audits_image" in on(["services/audits/Dockerfile"])
    assert "audits" in on(["services/shared/src/getaudits_shared/access_grant.py"])


def test_schedules_image_builds_only_when_its_recipe_changes() -> None:
    assert "schedules_image" in on(["services/schedules/Dockerfile"])
    assert "schedules_image" not in on(["services/schedules/src/getaudits_schedules/app.py"])


def test_shared_python_change_reaches_the_schedules_service() -> None:
    assert "schedules" in on(["services/shared/src/getaudits_shared/access_grant.py"])


def test_shared_python_change_reaches_every_service() -> None:
    got = on(["services/shared/src/getaudits_shared/access_grant.py"])
    assert {"platform", "forms", "e2e"} <= got


def test_remote_change_runs_web_configuration_and_e2e() -> None:
    assert on(["web/remotes/configuration/src/App.tsx"]) == {"web", "configuration", "e2e"}


def test_forms_remote_change_runs_web_and_e2e() -> None:
    assert on(["web/remotes/forms/src/App.tsx"]) == {"web", "forms_remote", "e2e"}


def test_forms_contract_change_checks_the_forms_client() -> None:
    assert {"forms", "web", "forms_remote"} <= on(["services/forms/openapi.json"])


def test_schedules_remote_change_runs_web_and_e2e() -> None:
    assert on(["web/remotes/schedules/src/App.tsx"]) == {"web", "schedules_remote", "e2e"}


def test_schedules_contract_change_checks_the_schedules_client() -> None:
    assert {"schedules", "web", "schedules_remote"} <= on(["services/schedules/openapi.json"])


def test_audits_remote_change_runs_web_and_e2e() -> None:
    assert on(["web/remotes/audits/src/App.tsx"]) == {"web", "audits_remote", "e2e"}


def test_audits_contract_change_checks_the_audits_client() -> None:
    assert {"audits", "web", "audits_remote"} <= on(["services/audits/openapi.json"])


def test_actions_remote_change_runs_web() -> None:
    assert on(["web/remotes/actions/src/App.tsx"]) == {"web", "actions_remote"}


def test_actions_contract_change_checks_the_actions_client() -> None:
    assert {"actions", "web", "actions_remote"} <= on(["services/actions/openapi.json"])


def test_forms_contract_change_checks_the_actions_client() -> None:
    """006 T15: the action settings screens read published checklist names."""
    assert "actions_remote" in on(["services/forms/openapi.json"])
    # The audits remote shows actions per question (006 T17).
    assert "audits_remote" in on(["services/actions/openapi.json"])


def test_reports_remote_change_runs_web() -> None:
    assert on(["web/remotes/reports/src/App.tsx"]) == {"web", "reports_remote"}


def test_workflows_remote_change_runs_web() -> None:
    """009 T5: the workflows remote is its own area; T6 added its e2e."""
    assert on(["web/remotes/workflows/src/App.tsx"]) == {"web", "workflows_remote", "e2e"}


def test_workflows_service_change_runs_its_job_and_e2e_not_the_image() -> None:
    """009 T6: workflows code runs its job and the e2e; only image files rebuild the image."""
    changed = on(["services/workflows/src/getaudits_workflows/engine.py"])
    assert {"workflows", "e2e"} <= changed
    assert "workflows_image" not in changed


def test_workflows_dockerfile_change_builds_the_workflows_image() -> None:
    assert {"workflows", "workflows_image"} <= on(["services/workflows/Dockerfile"])


def test_workflows_contract_change_checks_the_workflows_client() -> None:
    assert {"workflows", "web", "workflows_remote"} <= on(["services/workflows/openapi.json"])


def test_analytics_remote_change_runs_web() -> None:
    assert on(["web/remotes/analytics/src/App.tsx"]) == {"web", "analytics_remote"}


def test_analytics_openapi_change_checks_the_analytics_client() -> None:
    assert {"analytics", "web", "analytics_remote"} <= on(["services/analytics/openapi.json"])


def test_notifications_remote_change_runs_web() -> None:
    assert on(["web/remotes/notifications/src/App.tsx"]) == {"web", "notifications_remote"}


def test_notifications_contract_change_checks_the_notifications_client() -> None:
    """006 T26: the notifications remote reads the notifications, platform and forms contracts."""
    assert {"notifications", "web", "notifications_remote"} <= on(
        ["services/notifications/openapi.json"]
    )
    assert "notifications_remote" in on(["services/platform/openapi.json"])
    assert "notifications_remote" in on(["services/forms/openapi.json"])


def test_reports_contract_change_checks_the_reports_client() -> None:
    """006 T22: the reports remote reads the reports, platform and forms contracts."""
    assert {"reports", "web", "reports_remote"} <= on(["services/reports/openapi.json"])
    assert "reports_remote" in on(["services/platform/openapi.json"])
    assert "reports_remote" in on(["services/forms/openapi.json"])


def test_checklist_cases_reach_both_services_and_the_web() -> None:
    assert {"forms", "audits", "web"} <= on(["web/packages/checklist/tests/scoreCases.json"])


def test_answer_cases_reach_the_shared_tests_the_audits_service_and_the_web() -> None:
    # services/shared tests run in the platform job
    assert {"platform", "audits", "web"} <= on(["web/packages/checklist/tests/answerCases.json"])


def test_event_routes_reach_the_infra_check() -> None:
    # the SNS subscriptions' filter policies are built from ROUTES (005 T17)
    assert "infra" in on(["services/shared/src/getaudits_shared/events.py"])


def test_field_types_fixture_change_runs_the_forms_check() -> None:
    assert "forms" in on(["web/remotes/forms/tests/fieldTypes.json"])


def test_shared_ui_kit_change_reaches_every_web_consumer() -> None:
    assert on(["web/packages/ui-kit/src/kit.css"]) == {
        "web",
        "host",
        "configuration",
        "forms_remote",
        "schedules_remote",
        "audits_remote",
        "actions_remote",
        "reports_remote",
        "notifications_remote",
        "analytics_remote",
        "workflows_remote",
        "media_remote",
        "copilot_remote",
        "support_remote",
        "joining_remote",
        "templates",
        "e2e",
    }


def test_root_web_config_runs_every_web_package() -> None:
    for path in ("pnpm-lock.yaml", "tsconfig.base.json", "eslint.config.js", "web/budgets.json"):
        assert {"web", "web_all"} <= on([path]), path


def test_openapi_change_checks_the_generated_client() -> None:
    assert {"platform", "web", "configuration"} <= on(["services/platform/openapi.json"])


def test_infra_and_templates_are_separate() -> None:
    assert on(["deploy/terraform/dev/web.tf"]) == {"infra"}
    assert on(["services/_template/src/app.py"]) == {"templates"}


def test_lockfile_for_python_runs_python_parts() -> None:
    assert {"platform", "image", "infra", "e2e"} <= on(["uv.lock"])


def test_image_builds_only_when_its_recipe_or_dependencies_change() -> None:
    assert "image" in on(["services/platform/Dockerfile"])
    assert "image" in on(["services/platform/pyproject.toml"])
    assert "image" not in on(["services/platform/src/getaudits_platform/app.py"])


@pytest.mark.parametrize("path", [".github/workflows/ci.yml", "tools/ci_changes.py"])
def test_pipeline_change_runs_everything(path: str) -> None:
    assert on([path]) == set(cc.AREAS)


def test_unknown_base_runs_everything() -> None:
    assert cc.changed_files("0" * 40, "HEAD") is None
    assert cc.changed_files("", "HEAD") is None


def test_output_is_github_output_lines() -> None:
    lines = cc.output_lines({"web": True, "infra": False})
    assert lines == ["web=true", "infra=false"]


def test_reports_changes_run_the_reports_job_and_e2e() -> None:
    """006 T18: the reports service has its own job; its consumer runs in the local stack."""
    found = on(["services/reports/src/getaudits_reports/consumer_app.py"])
    assert {"reports", "e2e"} <= found
    assert "reports_image" not in found
    assert "reports_image" in on(["services/reports/Dockerfile"])


def test_notifications_changes_run_the_notifications_job() -> None:
    """006 T23: the notifications service has its own job; the image only on its recipe."""
    found = on(["services/notifications/src/getaudits_notifications/templates.py"])
    assert "notifications" in found
    assert "notifications_image" not in found
    assert "notifications_image" in on(["services/notifications/Dockerfile"])
    assert "notifications" in on(["services/shared/src/getaudits_shared/mail.py"])
    # T24: its consumer runs in the end to end stack.
    assert "e2e" in found


def test_workflows_service_change_runs_its_job() -> None:
    # 009 T2: the workflows service has its own job; T6 added its image and e2e
    assert on(["services/workflows/src/getaudits_workflows/app.py"]) == {"workflows", "e2e"}
    assert "workflows" in on(["services/shared/src/getaudits_shared/outbox.py"])


def test_media_service_change_runs_its_job_and_e2e_not_the_image() -> None:
    # 009 T8: the media service has its own job; T10 added its image, deploys and e2e
    assert on(["services/media/src/getaudits_media/app.py"]) == {"media", "e2e"}
    assert {"media", "media_image"} <= on(["services/media/Dockerfile"])
    assert {"copilot", "copilot_image"} <= on(["services/copilot/Dockerfile"])


def test_media_remote_and_contract() -> None:
    """009 T10: the media remote is its own area with the e2e; its contract checks the client."""
    assert on(["web/remotes/media/src/App.tsx"]) == {"web", "media_remote", "e2e"}
    assert {"media", "web", "media_remote"} <= on(["services/media/openapi.json"])
    assert "media" in on(["services/shared/src/getaudits_shared/consumer.py"])


def test_copilot_service_change_runs_its_job() -> None:
    # 010 T1: the copilot service has its own job; T13 adds the e2e stack.
    assert on(["services/copilot/src/getaudits_copilot/app.py"]) == {"copilot", "e2e"}
    assert "copilot" in on(["services/shared/src/getaudits_shared/consumer.py"])


def test_joining_service_change_runs_its_job() -> None:
    """033 T3: the joining service has its own job and is part of the e2e stack."""
    assert on(["services/joining/src/getaudits_joining/app.py"]) == {"joining", "e2e"}
    assert {"joining", "joining_image"} <= on(["services/joining/Dockerfile"])
    assert "joining" in on(["services/shared/src/getaudits_shared/passwords.py"])


def test_support_remote_and_contract() -> None:
    """027: the support remote, and its client when the platform contract changes."""
    assert on(["web/remotes/support/src/App.tsx"]) == {"web", "support_remote", "e2e"}
    assert "support_remote" in on(["services/platform/openapi.json"])


def test_joining_remote_and_its_two_contracts() -> None:
    """033 T4: the joining remote, and its clients when either service's contract changes."""
    assert on(["web/remotes/joining/src/App.tsx"]) == {"web", "joining_remote", "e2e"}
    assert {"web", "joining_remote"} <= on(["services/joining/openapi.json"])
    assert "joining_remote" in on(["services/platform/openapi.json"])


def test_copilot_remote_and_contract() -> None:
    """010 T9: the copilot remote, and its client when the copilot contract changes."""
    # 010 T13: the e2e stack runs the copilot remote and service.
    assert on(["web/remotes/copilot/src/App.tsx"]) == {"web", "copilot_remote", "e2e"}
    assert "e2e" in on(["services/copilot/src/getaudits_copilot/routes/chat.py"])
    assert {"copilot", "web", "copilot_remote"} <= on(["services/copilot/openapi.json"])
    # 010 T11, T12: forms and analytics generate copilot clients too.
    assert {"forms_remote", "analytics_remote"} <= on(["services/copilot/openapi.json"])
