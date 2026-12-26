"""Task T24: the local stack prepares a migrated, seeded database and the files the stack reads."""

from __future__ import annotations

import importlib.util
import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest

STACK = Path(__file__).resolve().parents[1] / "local-stack.py"
_spec = importlib.util.spec_from_file_location("local_stack", STACK)
assert _spec is not None and _spec.loader is not None
stack = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stack)

ADMIN_URL = os.environ.get(
    "GETAUDITS_TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/getaudits"
)


def _postgres_up() -> bool:
    try:
        psycopg.connect(ADMIN_URL, connect_timeout=3).close()
    except psycopg.OperationalError:
        return False
    return True


pytestmark = pytest.mark.skipif(not _postgres_up(), reason="local Postgres is not running")


def test_prepare_builds_a_fresh_seeded_database(tmp_path: Path) -> None:
    name = f"ga_e2e_test_{uuid.uuid4().hex[:8]}"
    try:
        seed = stack.prepare(ADMIN_URL, name, tmp_path)
        users = json.loads((tmp_path / "users.json").read_text(encoding="utf-8"))
        assert users["e2e-a-admin"] == seed["a"]["tenant_id"]
        assert users["e2e-b-auditor"] == seed["b"]["tenant_id"]
        # 008 T12: a third tenant that no other test touches, for the first sign in test.
        assert users["e2e-c-admin"] == seed["c"]["tenant_id"]
        # 009 T19: a fourth for the billing spec, whose seat limit no other spec may meet.
        assert users["e2e-d-owner"] == seed["d"]["tenant_id"]
        assert json.loads((tmp_path / "seed.json").read_text(encoding="utf-8")) == seed
        # Invitations from the fake identity start empty on every prepare (T17).
        assert (tmp_path / "invites.jsonl").read_text(encoding="utf-8") == ""

        # 003 T17: the forms schema is migrated in the same database, and an ES256 key file
        # exists for the platform's local grant signer.
        with psycopg.connect(stack.forms_url(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT current_user").fetchone() == ("forms_app",)
            assert conn.execute("SELECT count(*) FROM forms.checklists").fetchone() == (0,)
        # 004 T15: and the schedules schema, with the daily job's tenant list.
        with psycopg.connect(stack.schedules_url(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT current_user").fetchone() == ("schedules_app",)
            assert conn.execute("SELECT count(*) FROM schedules.schedules").fetchone() == (0,)
            assert conn.execute(
                "SELECT count(*) FROM schedules.tenants_to_extend('2100-01-01')"
            ).fetchone() == (0,)
        # 005 T18: and the audits schema, signed in as its own app role.
        with psycopg.connect(stack.audits_url(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT current_user").fetchone() == ("audits_app",)
            assert conn.execute("SELECT count(*) FROM audits.audits").fetchone() == (0,)
        # A fresh, empty attachments folder and a new signing secret on every prepare.
        assert (tmp_path / stack.BLOBS).is_dir()
        assert not any((tmp_path / stack.BLOBS).iterdir())
        assert len((tmp_path / stack.BLOBS_SECRET).read_text(encoding="utf-8").strip()) >= 64
        from getaudits_shared.access_grant import LocalSigner

        assert LocalSigner.from_pem_file(tmp_path / stack.ACCESS_KEY).public_key() is not None

        # The platform role can sign in with the stack's url and sees rows only with a tenant set.
        app_url = stack.app_url(ADMIN_URL, name)
        with psycopg.connect(app_url) as conn:
            assert conn.execute("SELECT count(*) FROM platform.companies").fetchone() == (0,)

        # Running it again starts from scratch rather than adding a second seed.
        stack.prepare(ADMIN_URL, name, tmp_path)
        with psycopg.connect(stack.with_database(ADMIN_URL, name)) as conn:
            assert conn.execute("SELECT count(*) FROM platform.tenants").fetchone() == (4,)
            # No seeded tenant has finished get started (008 plan A7).
            assert conn.execute(
                "SELECT count(*) FROM platform.tenants WHERE get_started_done_at IS NOT NULL"
            ).fetchone() == (0,)
    finally:
        stack.drop_database(ADMIN_URL, name)


def test_refuses_database_names_outside_the_stack_pattern(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a stack database name"):
        stack.prepare(ADMIN_URL, "getaudits", tmp_path)


def test_platform_sends_codes_to_the_sms_log_and_mints_code_sign_ins_locally() -> None:
    """009 T30: mobile code sign-in works on the local stack without SMS or Cognito."""
    env = stack.platform_env(ADMIN_URL, "getaudits_e2e")
    assert env["GETAUDITS_SMS"] == "fake"
    assert env["GETAUDITS_FAKE_SMS_LOG"].endswith(stack.SMS)
    assert env["GETAUDITS_FAKE_ISSUER_URL"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"


def test_platform_environment_points_at_the_issuer_and_database() -> None:
    env = stack.platform_env(ADMIN_URL, "getaudits_e2e")
    assert env["GETAUDITS_COGNITO_ISSUER"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"
    assert (
        env["GETAUDITS_JWKS_URL"] == f"http://127.0.0.1:{stack.ISSUER_PORT}/.well-known/jwks.json"
    )
    assert env["GETAUDITS_COGNITO_CLIENT_ID"] == stack.CLIENT_ID
    assert "platform_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    # Invitations go to the fake identity, whose log the issuer reads (002 T17).
    assert env["GETAUDITS_IDENTITY"] == "fake"
    assert env["GETAUDITS_FAKE_IDENTITY_LOG"].endswith("invites.jsonl")

    # 003 T17: the platform signs access grants with the stack's local key.
    assert env["GETAUDITS_ACCESS_SIGNER"] == "local"
    assert env["GETAUDITS_ACCESS_KEY_FILE"].endswith(stack.ACCESS_KEY)

    # 009 T19: billing calls the fake Razorpay on this machine, with a catalogue that parses.
    assert env["GETAUDITS_RAZORPAY_BASE_URL"] == f"http://127.0.0.1:{stack.RAZORPAY_PORT}/v1"
    from getaudits_platform.billing import parse_catalogue

    catalogue = parse_catalogue(env["GETAUDITS_BILLING_PLANS"])
    assert [p.code for p in catalogue.plans] == ["starter", "business"]
    assert catalogue.on_sale


def test_fake_razorpay_sends_signed_webhooks_to_the_platform() -> None:
    args = stack.razorpay_args()
    value = dict(zip(args[::2], args[1::2], strict=True))
    assert value["--port"] == str(stack.RAZORPAY_PORT) == "8741"
    assert value["--webhook-url"] == (f"{stack.GATEWAY_ORIGIN}/api/platform/billing/webhook")
    env = stack.platform_env(ADMIN_URL, "getaudits_e2e")
    assert value["--webhook-secret"] == env["GETAUDITS_RAZORPAY_WEBHOOK_SECRET"]
    assert value["--key-id"] == env["GETAUDITS_RAZORPAY_KEY_ID"]
    assert value["--key-secret"] == env["GETAUDITS_RAZORPAY_KEY_SECRET"]
    assert value["--yearly-plans"] == "plan_local_starter_yearly,plan_local_business_yearly"
    assert value["--prices"] == (
        "plan_local_starter_monthly=69900,plan_local_starter_yearly=670800,"
        "plan_local_business_monthly=199900,plan_local_business_yearly=1918800"
    )
    used = {stack.PUBLIC_PORT, *stack.CONSUMER_PORTS.values(), *stack.SWEEPER_PORTS.values()}
    assert stack.RAZORPAY_PORT not in used


def test_forms_environment_verifies_grants_from_the_platform() -> None:
    env = stack.forms_env(ADMIN_URL, "getaudits_e2e")
    assert "forms_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    assert env["GETAUDITS_COGNITO_ISSUER"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"
    assert env["GETAUDITS_ACCESS_JWKS_URL"] == (
        f"http://127.0.0.1:{stack.PLATFORM_PORT}/api/platform/access-keys.json"
    )
    assert stack.FORMS_PORT == 8703


def test_schedules_environment_verifies_grants_from_the_platform() -> None:
    env = stack.schedules_env(ADMIN_URL, "getaudits_e2e")
    assert "schedules_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    assert env["GETAUDITS_COGNITO_ISSUER"] == f"http://127.0.0.1:{stack.ISSUER_PORT}"
    assert env["GETAUDITS_ACCESS_JWKS_URL"] == (
        f"http://127.0.0.1:{stack.PLATFORM_PORT}/api/platform/access-keys.json"
    )
    assert stack.SCHEDULES_PORT == 8704


def test_audits_environment_uses_a_local_folder_for_files(tmp_path: Path) -> None:
    (tmp_path / stack.BLOBS_SECRET).write_text("ab" * 32, encoding="utf-8")
    env = stack.audits_env(ADMIN_URL, "getaudits_e2e", tmp_path)
    assert "audits_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_DATABASE_URL"].endswith("/getaudits_e2e")
    assert env["GETAUDITS_ACCESS_JWKS_URL"] == (
        f"http://127.0.0.1:{stack.PLATFORM_PORT}/api/platform/access-keys.json"
    )
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / stack.BLOBS)
    assert env["GETAUDITS_LOCAL_BLOBS_SECRET"] == "ab" * 32
    # Never the bucket: local runs keep files on this machine.
    assert "GETAUDITS_AUDIT_FILES_BUCKET" not in env
    assert env["GETAUDITS_FORMS_INVOKE_URL"] == (
        f"http://127.0.0.1:{stack.FORMS_INTERNAL_PORT}/invoke"
    )
    # 009 T15: governance's location rules come from the platform's internal app.
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"] == (
        f"http://127.0.0.1:{stack.PLATFORM_INTERNAL_PORT}/invoke"
    )
    assert stack.AUDITS_PORT == 8705


def test_every_consuming_service_has_a_local_consumer() -> None:
    from getaudits_shared.events import SERVICES

    assert set(stack.CONSUMER_PORTS) == set(SERVICES)
    urls = stack.consumer_urls()
    for service, port in stack.CONSUMER_PORTS.items():
        assert urls[service] == f"http://127.0.0.1:{port}/events"
    # Ports clear of the services' own (8701 to 8705).
    assert all(port >= 8710 for port in stack.CONSUMER_PORTS.values())
    env = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "schedules")
    assert "schedules_app" in env["GETAUDITS_DATABASE_URL"]


def test_the_relay_reads_each_outbox_as_its_own_service() -> None:
    targets = stack.relay_targets(ADMIN_URL, "getaudits_e2e")
    assert [schema for schema, _ in targets] == [
        "forms",
        "schedules",
        "audits",
        "actions",
        "reports",
        "workflows",
        "media",
        "copilot",
        "analytics",
        "notifications",
        "joining",
    ]
    for schema, url in targets:
        assert f"{schema}_app" in url
        assert url.endswith("/getaudits_e2e")


def test_actions_consumer_reaches_the_platform_internal_app() -> None:
    """006 T7 (plan A1, A3): the actions consumer copies places and people from the platform."""
    assert stack.CONSUMER_PORTS["actions"] == 8716
    assert stack.PLATFORM_INTERNAL_PORT == 8722
    env = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "actions")
    assert "actions_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    internal = stack.platform_internal_env(ADMIN_URL, "getaudits_e2e")
    assert "platform_app" in internal["GETAUDITS_DATABASE_URL"]


def test_reports_consumer_and_relay_use_the_reports_role() -> None:
    """006 T18 (plan A1, A14): reports keeps its copies with its own role and relays its outbox."""
    assert stack.CONSUMER_PORTS["reports"] == 8717
    env = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "reports")
    assert "reports_app" in env["GETAUDITS_DATABASE_URL"]
    assert "reports" in stack.RELAY_SCHEMAS


def test_reports_consumer_makes_reports_locally(tmp_path: Path) -> None:
    """006 T20 (plan A16): the reports consumer reads audits and places from the internal apps,
    keeps PDFs in the stack's folder, signs links and fetches photos from the audits API."""
    (tmp_path / stack.BLOBS_SECRET).write_text("s3cret\n", encoding="utf-8")
    env = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "reports", tmp_path)
    assert env["GETAUDITS_AUDITS_INVOKE_URL"] == "http://127.0.0.1:8721/invoke"
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / stack.BLOBS)
    assert env["GETAUDITS_LOCAL_BLOBS_SECRET"] == "s3cret"
    assert env["GETAUDITS_REPORT_LINK_KEY"]
    assert env["GETAUDITS_LOCAL_FILES_ORIGIN"] == "http://127.0.0.1:8705"
    internal = stack.audits_internal_env(ADMIN_URL, "getaudits_e2e", tmp_path)
    assert "audits_app" in internal["GETAUDITS_DATABASE_URL"]
    assert internal["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / stack.BLOBS)
    assert stack.AUDITS_INTERNAL_PORT == 8721


def test_notifications_consumer_writes_emails_to_a_file(tmp_path: Path) -> None:
    """006 T24 (plan A19, A20): people from the platform's internal app, emails to a file in the
    stack's folder, links on the gateway's address."""
    assert stack.CONSUMER_PORTS["notifications"] == 8718
    env = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "notifications", tmp_path)
    assert "notifications_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    assert env["GETAUDITS_MAIL_FILE"] == str(tmp_path / "mail.jsonl")
    assert env["GETAUDITS_PUBLIC_ORIGIN"] == "http://127.0.0.1:4300"
    assert "GETAUDITS_SES_SENDER" not in env


def test_006_services_have_their_own_ports() -> None:
    """006 T29: the actions, reports and notifications APIs and the two sweepers."""
    ports = [
        stack.ACTIONS_PORT,
        stack.REPORTS_PORT,
        stack.NOTIFICATIONS_PORT,
        stack.SWEEPER_PORTS["actions"],
        stack.SWEEPER_PORTS["notifications"],
    ]
    assert ports == [8706, 8707, 8708, 8731, 8732]
    taken = {
        stack.ISSUER_PORT,
        stack.PLATFORM_PORT,
        stack.FORMS_PORT,
        stack.SCHEDULES_PORT,
        stack.AUDITS_PORT,
        stack.PLATFORM_INTERNAL_PORT,
        stack.AUDITS_INTERNAL_PORT,
        *stack.CONSUMER_PORTS.values(),
    }
    assert not taken & set(ports)


def test_actions_api_keeps_evidence_locally_and_mails_to_a_file(tmp_path: Path) -> None:
    (tmp_path / stack.BLOBS_SECRET).write_text("ab" * 32, encoding="utf-8")
    env = stack.actions_env(ADMIN_URL, "getaudits_e2e", tmp_path)
    assert "actions_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_ACCESS_JWKS_URL"].endswith("/api/platform/access-keys.json")
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / stack.BLOBS)
    assert env["GETAUDITS_THIRD_PARTY_SECRET"]
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    assert env["GETAUDITS_MAIL_FILE"] == str(tmp_path / stack.MAIL_FILE)
    assert "GETAUDITS_ACTION_FILES_BUCKET" not in env
    assert "GETAUDITS_SES_SENDER" not in env


def test_reports_api_uses_the_same_store_and_link_key_as_its_consumer(tmp_path: Path) -> None:
    (tmp_path / stack.BLOBS_SECRET).write_text("ab" * 32, encoding="utf-8")
    env = stack.reports_env(ADMIN_URL, "getaudits_e2e", tmp_path)
    consumer = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "reports", tmp_path)
    assert "reports_app" in env["GETAUDITS_DATABASE_URL"]
    for key in (
        "GETAUDITS_LOCAL_BLOBS_DIR",
        "GETAUDITS_LOCAL_BLOBS_SECRET",
        "GETAUDITS_REPORT_LINK_KEY",
        "GETAUDITS_AUDITS_INVOKE_URL",
        "GETAUDITS_PLATFORM_INVOKE_URL",
        "GETAUDITS_LOCAL_FILES_ORIGIN",
    ):
        assert env[key] == consumer[key], key
    assert "GETAUDITS_REPORT_FILES_BUCKET" not in env


def test_notifications_api_and_sweeper_resolve_people_and_mail_to_a_file(tmp_path: Path) -> None:
    api = stack.notifications_env(ADMIN_URL, "getaudits_e2e", tmp_path)
    assert "notifications_app" in api["GETAUDITS_DATABASE_URL"]
    assert api["GETAUDITS_ACCESS_JWKS_URL"].endswith("/api/platform/access-keys.json")
    assert api["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    assert api["GETAUDITS_MAIL_FILE"] == str(tmp_path / stack.MAIL_FILE)
    sweeper = stack.sweeper_env(ADMIN_URL, "getaudits_e2e", "notifications", tmp_path)
    consumer = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "notifications", tmp_path)
    assert sweeper == consumer
    reminders = stack.sweeper_env(ADMIN_URL, "getaudits_e2e", "actions", tmp_path)
    assert set(reminders) == {"GETAUDITS_DATABASE_URL"}
    assert "actions_app" in reminders["GETAUDITS_DATABASE_URL"]
    assert api["GETAUDITS_WEBHOOK_KEY"] == stack.WEBHOOK_KEY
    assert stack.SWEEPER_APPS == {
        "actions": "getaudits_actions.reminders_app:app",
        "notifications": "getaudits_notifications.sweeper_app:app",
        "workflows": "getaudits_workflows.sweeper_app:app",
        "action-schedules": "getaudits_actions.schedules_app:app",
        "webhooks": "getaudits_notifications.webhooks_app:app",
        "copilot": "getaudits_copilot.sweeper_app:app",
        "joining": "getaudits_joining.sweeper_main:app",
    }


def test_009_sweepers_have_their_settings(tmp_path: Path) -> None:
    """009 T27: action schedules read the platform; webhooks send like the consumer, with a key."""
    schedules = stack.sweeper_env(ADMIN_URL, "getaudits_e2e", "action-schedules", tmp_path)
    assert "actions_app" in schedules["GETAUDITS_DATABASE_URL"]
    assert schedules["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    webhooks = stack.sweeper_env(ADMIN_URL, "getaudits_e2e", "webhooks", tmp_path)
    consumer = stack.consumer_env(ADMIN_URL, "getaudits_e2e", "notifications", tmp_path)
    assert webhooks == {**consumer, "GETAUDITS_WEBHOOK_KEY": stack.WEBHOOK_KEY}
    assert len(bytes.fromhex(stack.WEBHOOK_KEY)) == 32
    assert [stack.SWEEPER_PORTS[s] for s in ("action-schedules", "webhooks")] == [8734, 8735]


def test_analytics_api_reaches_the_internal_apps_it_reads() -> None:
    """007 T24: analytics reads audits, schedules, actions and platform internal apps (plan A4)."""
    env = stack.analytics_env("postgresql://u:p@127.0.0.1:5433/postgres", "getaudits_e2e")
    assert "analytics_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_ACCESS_JWKS_URL"].endswith("/api/platform/access-keys.json")
    for name, port in (
        ("AUDITS", stack.AUDITS_INTERNAL_PORT),
        ("SCHEDULES", stack.SCHEDULES_INTERNAL_PORT),
        ("ACTIONS", stack.ACTIONS_INTERNAL_PORT),
        ("PLATFORM", stack.PLATFORM_INTERNAL_PORT),
        ("FORMS", stack.FORMS_INTERNAL_PORT),  # configuration health (009 T12)
    ):
        assert env[f"GETAUDITS_{name}_INVOKE_URL"] == f"http://127.0.0.1:{port}/invoke"


def test_009_forms_internal_app_has_its_own_port_and_role(tmp_path: Path) -> None:
    assert stack.FORMS_INTERNAL_PORT == 8727
    (tmp_path / stack.BLOBS_SECRET).write_text("s", encoding="utf-8")
    url = "postgresql://u:p@127.0.0.1:5433/postgres"
    env = stack.internal_env(url, "getaudits_e2e", "forms", tmp_path)
    assert "forms_app" in env["GETAUDITS_DATABASE_URL"]
    # 019 plan A4: it signs question picture links in the same folder as the forms API.
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / stack.BLOBS)


def test_007_processes_have_their_own_ports() -> None:
    ports = [stack.ANALYTICS_PORT, stack.SCHEDULES_INTERNAL_PORT, stack.ACTIONS_INTERNAL_PORT]
    assert ports == [8709, 8723, 8724]
    taken = {
        stack.ISSUER_PORT,
        stack.PLATFORM_PORT,
        stack.FORMS_PORT,
        stack.SCHEDULES_PORT,
        stack.AUDITS_PORT,
        stack.ACTIONS_PORT,
        stack.REPORTS_PORT,
        stack.NOTIFICATIONS_PORT,
        stack.PLATFORM_INTERNAL_PORT,
        stack.AUDITS_INTERNAL_PORT,
        *stack.SWEEPER_PORTS.values(),
        *stack.CONSUMER_PORTS.values(),
    }
    assert not taken & set(ports)


def test_schedules_and_actions_internal_apps_use_their_own_roles(tmp_path: Path) -> None:
    (tmp_path / "blobs-secret.txt").write_text("s", encoding="utf-8")
    url = "postgresql://u:p@127.0.0.1:5433/postgres"
    for service in ("schedules", "actions"):
        env = stack.internal_env(url, "getaudits_e2e", service, tmp_path)
        assert f"{service}_app" in env["GETAUDITS_DATABASE_URL"]
    # 009 T7: the actions one signs links to evidence for the media gallery.
    actions = stack.internal_env(url, "getaudits_e2e", "actions", tmp_path)
    assert actions["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / "blobs")
    assert "GETAUDITS_LOCAL_BLOBS_DIR" not in stack.internal_env(url, "getaudits_e2e", "schedules")


def test_forms_keeps_request_files_locally_mails_to_a_file_and_names_support(
    tmp_path: Path,
) -> None:
    """008 T12: template requests work in the local stack without AWS (plan A4, A5, A7)."""
    (tmp_path / stack.BLOBS_SECRET).write_text("ab" * 32, encoding="utf-8")
    env = stack.forms_env(ADMIN_URL, "getaudits_e2e", tmp_path)
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / stack.BLOBS)
    assert env["GETAUDITS_LOCAL_BLOBS_SECRET"] == "ab" * 32
    assert env["GETAUDITS_MAIL_FILE"] == str(tmp_path / stack.MAIL_FILE)
    assert env["GETAUDITS_SUPPORT_EMAIL"] == stack.SUPPORT_EMAIL
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"] == "http://127.0.0.1:8722/invoke"
    assert "GETAUDITS_TEMPLATE_REQUESTS_BUCKET" not in env
    assert "GETAUDITS_SES_SENDER" not in env


def test_public_api_apps_use_their_services_settings(tmp_path: Path) -> None:
    """011 T12 (plan A13): each public app runs as its own service's role; schedules resolves
    picks through the platform and audits internal apps (plan A15)."""
    (tmp_path / stack.BLOBS_SECRET).write_text("s", encoding="utf-8")
    envs = stack.public_envs("postgresql://u:p@127.0.0.1:5433/postgres", "getaudits_e2e", tmp_path)
    assert set(envs) == {"platform", "audits", "actions", "schedules", "analytics"}
    for service in ("audits", "actions", "schedules", "analytics"):
        assert f"{service}_app" in envs[service]["GETAUDITS_DATABASE_URL"]
    assert envs["platform"]["GETAUDITS_ACCESS_KEY_FILE"] == str(tmp_path / stack.ACCESS_KEY)
    schedules = envs["schedules"]
    assert schedules["GETAUDITS_PLATFORM_INVOKE_URL"].endswith(
        f":{stack.PLATFORM_INTERNAL_PORT}/invoke"
    )
    assert schedules["GETAUDITS_AUDITS_INVOKE_URL"].endswith(
        f":{stack.AUDITS_INTERNAL_PORT}/invoke"
    )
    assert stack.PUBLIC_PORT == 8740


def test_settings_under_ignores_the_parent_shells_getaudits_variables(monkeypatch) -> None:
    """CodeAnt on #403: a GETAUDITS_* variable of the shell never reaches a public app."""
    monkeypatch.setenv("GETAUDITS_STRAY", "from the shell")
    monkeypatch.setenv("PATH_KEPT", "yes")
    seen = stack._settings_under(
        {"GETAUDITS_OWN": "given"},
        lambda: {k: v for k, v in os.environ.items() if k.startswith(("GETAUDITS_", "PATH_KEPT"))},
    )
    assert seen == {"GETAUDITS_OWN": "given", "PATH_KEPT": "yes"}
    assert os.environ["GETAUDITS_STRAY"] == "from the shell"
    assert "GETAUDITS_OWN" not in os.environ


def test_public_stack_sends_each_path_to_its_service(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from getaudits_shared.access_grant import LocalSigner

    (tmp_path / stack.BLOBS_SECRET).write_text("s", encoding="utf-8")
    (tmp_path / stack.INVITES).write_text("", encoding="utf-8")
    LocalSigner.write_new_key(tmp_path / stack.ACCESS_KEY)
    before = dict(os.environ)
    app = stack.public_stack("postgresql://u:p@127.0.0.1:5433/postgres", "getaudits_e2e", tmp_path)
    assert dict(os.environ) == before  # settings were read without changing the environment
    client = TestClient(app)  # no lifespan: nothing here opens a pool
    reference = client.get("/v1/openapi.json")
    assert reference.status_code == 200
    assert reference.json()["openapi"] == "3.1.0"
    assert client.get("/health").json() == {"status": "ok"}
    missing = client.get("/v1/nothing")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    # Without the gateway's grant, every service refuses.
    for path in (
        "/v1/locations",
        "/v1/audits",
        "/v1/actions",
        "/v1/schedules",
        "/v1/reporting/actions",
    ):
        res = client.get(path)
        assert res.status_code == 401, path
        assert res.json()["error"]["code"] == "missing_grant"


def test_workflows_reaches_the_platform_and_keeps_signatures_locally(tmp_path: Path) -> None:
    """009 T6: the workflows API, consumer, sweeper and relay run in the local stack."""
    (tmp_path / "blobs-secret.txt").write_text("s", encoding="utf-8")
    url = "postgresql://u:p@127.0.0.1:5433/postgres"
    env = stack.workflows_env(url, "getaudits_e2e", tmp_path)
    assert "workflows_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"].endswith(f":{stack.PLATFORM_INTERNAL_PORT}/invoke")
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / "blobs")
    consumer = stack.consumer_env(url, "getaudits_e2e", "workflows", tmp_path)
    assert "GETAUDITS_PLATFORM_INVOKE_URL" in consumer
    sweeper = stack.sweeper_env(url, "getaudits_e2e", "workflows", tmp_path)
    assert set(sweeper) == {"GETAUDITS_DATABASE_URL"}
    assert "workflows" in stack.RELAY_SCHEMAS


def test_009_processes_have_their_own_ports() -> None:
    ports = [
        stack.WORKFLOWS_PORT,
        stack.CONSUMER_PORTS["workflows"],
        stack.SWEEPER_PORTS["workflows"],
    ]
    assert ports == [8710, 8725, 8733]
    others = {
        stack.ISSUER_PORT,
        stack.PLATFORM_PORT,
        stack.FORMS_PORT,
        stack.SCHEDULES_PORT,
        stack.AUDITS_PORT,
        stack.ACTIONS_PORT,
        stack.REPORTS_PORT,
        stack.NOTIFICATIONS_PORT,
        stack.ANALYTICS_PORT,
        stack.PLATFORM_INTERNAL_PORT,
        stack.AUDITS_INTERNAL_PORT,
        stack.SCHEDULES_INTERNAL_PORT,
        stack.ACTIONS_INTERNAL_PORT,
        stack.PUBLIC_PORT,
        stack.MEDIA_PORT,
        *(p for s, p in stack.SWEEPER_PORTS.items() if s != "workflows"),
        *(p for s, p in stack.CONSUMER_PORTS.items() if s != "workflows"),
    }
    assert not others & set(ports)


def test_media_reaches_audits_and_actions_and_keeps_reports_locally(tmp_path: Path) -> None:
    """009 T10: the media API, consumer and relay run in the local stack."""
    (tmp_path / "blobs-secret.txt").write_text("s", encoding="utf-8")
    url = "postgresql://u:p@127.0.0.1:5433/postgres"
    env = stack.media_env(url, "getaudits_e2e", tmp_path)
    assert "media_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_AUDITS_INVOKE_URL"].endswith(f":{stack.AUDITS_INTERNAL_PORT}/invoke")
    assert env["GETAUDITS_ACTIONS_INVOKE_URL"].endswith(f":{stack.ACTIONS_INTERNAL_PORT}/invoke")
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / "blobs")
    consumer = stack.consumer_env(url, "getaudits_e2e", "media", tmp_path)
    assert consumer["GETAUDITS_LOCAL_FILES_ORIGIN"] == stack.GATEWAY_ORIGIN
    assert "GETAUDITS_ACTIONS_INVOKE_URL" in consumer
    assert "media" in stack.RELAY_SCHEMAS


def test_media_processes_have_their_own_ports() -> None:
    ports = [stack.MEDIA_PORT, stack.CONSUMER_PORTS["media"]]
    assert ports == [8711, 8726]
    others = {
        stack.ISSUER_PORT,
        stack.PLATFORM_PORT,
        stack.WORKFLOWS_PORT,
        stack.ANALYTICS_PORT,
        stack.PLATFORM_INTERNAL_PORT,
        stack.AUDITS_INTERNAL_PORT,
        stack.SCHEDULES_INTERNAL_PORT,
        stack.ACTIONS_INTERNAL_PORT,
        stack.PUBLIC_PORT,
        *stack.SWEEPER_PORTS.values(),
        *(p for s, p in stack.CONSUMER_PORTS.items() if s != "media"),
    }
    assert not others & set(ports)


def test_copilot_runs_the_scripted_model_and_reads_figures_from_analytics(tmp_path: Path) -> None:
    """010 T10: the copilot API, its sweeper and relay and the analytics internal app run in the
    local stack, never with a real model."""
    (tmp_path / "blobs-secret.txt").write_text("s", encoding="utf-8")
    url = "postgresql://u:p@127.0.0.1:5433/postgres"
    env = stack.copilot_env(url, "getaudits_e2e", tmp_path)
    assert "copilot_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_AI_BACKEND"] == "scripted"
    assert "GETAUDITS_AI_SCRIPT_FILE" not in env  # no script written yet
    assert env["GETAUDITS_ANALYTICS_INVOKE_URL"] == "http://127.0.0.1:8729/invoke"
    assert env["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / "blobs")
    (tmp_path / stack.COPILOT_SCRIPT).write_text('{"replies": ["Hello"]}', encoding="utf-8")
    env = stack.copilot_env(url, "getaudits_e2e", tmp_path)
    assert env["GETAUDITS_AI_SCRIPT_FILE"] == str(tmp_path / stack.COPILOT_SCRIPT)
    internal = stack.analytics_internal_env(url, "getaudits_e2e")
    assert "analytics_app" in internal["GETAUDITS_DATABASE_URL"]
    assert internal["GETAUDITS_ACCESS_JWKS_URL"].endswith("/api/platform/access-keys.json")
    assert internal["GETAUDITS_PLATFORM_INVOKE_URL"].endswith(
        f":{stack.PLATFORM_INTERNAL_PORT}/invoke"
    )
    assert internal["GETAUDITS_SCHEDULES_INVOKE_URL"].endswith(
        f":{stack.SCHEDULES_INTERNAL_PORT}/invoke"
    )
    sweeper = stack.sweeper_env(url, "getaudits_e2e", "copilot", tmp_path)
    assert "copilot_app" in sweeper["GETAUDITS_DATABASE_URL"]
    assert sweeper["GETAUDITS_LOCAL_BLOBS_DIR"] == str(tmp_path / "blobs")
    assert stack.SWEEPER_APPS["copilot"] == "getaudits_copilot.sweeper_app:app"


def test_joining_asks_the_platform_and_writes_mail_to_the_file(tmp_path: Path) -> None:
    """033 T3: invitations run in the local stack; the accounts are the platform's to make."""
    url = "postgresql://u:p@127.0.0.1:5433/postgres"
    env = stack.joining_env(url, "getaudits_e2e", tmp_path)
    assert "joining_app" in env["GETAUDITS_DATABASE_URL"]
    assert env["GETAUDITS_PLATFORM_INVOKE_URL"].endswith(f":{stack.PLATFORM_INTERNAL_PORT}/invoke")
    assert env["GETAUDITS_MAIL_FILE"] == str(tmp_path / stack.MAIL_FILE)
    assert len(env["GETAUDITS_JOINING_LINK_KEY"]) >= 32
    assert stack.sweeper_env(url, "getaudits_e2e", "joining", tmp_path) == env
    assert (stack.JOINING_PORT, stack.SWEEPER_PORTS["joining"]) == (8713, 8737)
    # Both platform processes read and write the same fake accounts.
    internal = stack.platform_internal_env(url, "getaudits_e2e", tmp_path)
    assert internal["GETAUDITS_FAKE_IDENTITY_LOG"] == str(tmp_path / stack.INVITES)


def test_copilot_processes_have_their_own_ports() -> None:
    ports = [stack.COPILOT_PORT, stack.ANALYTICS_INTERNAL_PORT, stack.SWEEPER_PORTS["copilot"]]
    assert ports == [8712, 8729, 8736]
    others = {
        stack.ISSUER_PORT,
        stack.PLATFORM_PORT,
        stack.FORMS_PORT,
        stack.SCHEDULES_PORT,
        stack.AUDITS_PORT,
        stack.ACTIONS_PORT,
        stack.REPORTS_PORT,
        stack.NOTIFICATIONS_PORT,
        stack.ANALYTICS_PORT,
        stack.WORKFLOWS_PORT,
        stack.MEDIA_PORT,
        stack.JOINING_PORT,
        stack.PLATFORM_INTERNAL_PORT,
        stack.AUDITS_INTERNAL_PORT,
        stack.SCHEDULES_INTERNAL_PORT,
        stack.ACTIONS_INTERNAL_PORT,
        stack.FORMS_INTERNAL_PORT,
        stack.PUBLIC_PORT,
        stack.RAZORPAY_PORT,
        *(p for s, p in stack.SWEEPER_PORTS.items() if s != "copilot"),
        *stack.CONSUMER_PORTS.values(),
    }
    assert not others & set(ports)
