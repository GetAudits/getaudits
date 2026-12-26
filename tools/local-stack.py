"""Local stack for the end to end suite (task T24; plan, Local development).

    uv run python tools/local-stack.py prepare    fresh database `getaudits_e2e`, migrated and
                                                  seeded; writes web/e2e/.stack/{seed,users}.json
    uv run python tools/local-stack.py issuer     fake token issuer on 127.0.0.1:8701
    uv run python tools/local-stack.py platform   platform service (uvicorn) on 127.0.0.1:8702
    uv run python tools/local-stack.py forms      forms service (uvicorn) on 127.0.0.1:8703
                                                  (request files in web/e2e/.stack/blobs,
                                                  emails to mail.jsonl)
    uv run python tools/local-stack.py schedules  schedules service (uvicorn) on 127.0.0.1:8704
    uv run python tools/local-stack.py audits     audits service (uvicorn) on 127.0.0.1:8705,
                                                  attachments in web/e2e/.stack/blobs
    uv run python tools/local-stack.py actions    actions service on 127.0.0.1:8706 (evidence in
                                                  web/e2e/.stack/blobs, emails to mail.jsonl)
    uv run python tools/local-stack.py reports    reports service on 127.0.0.1:8707
    uv run python tools/local-stack.py notifications
                                                  notifications service on 127.0.0.1:8708
    uv run python tools/local-stack.py workflows  workflows service on 127.0.0.1:8710
    uv run python tools/local-stack.py media      media service on 127.0.0.1:8711 (report PDFs
                                                  in web/e2e/.stack/blobs)
    uv run python tools/local-stack.py copilot    copilot service on 127.0.0.1:8712 with the
                                                  scripted model (replies from
                                                  web/e2e/.stack/copilot-script.json when it
                                                  exists), uploads in web/e2e/.stack/blobs
    uv run python tools/local-stack.py joining    joining service on 127.0.0.1:8713 (invitation
                                                  emails go to web/e2e/.stack/mail.jsonl)
    uv run python tools/local-stack.py sweeper <actions|notifications|workflows|
                                                action-schedules|webhooks|copilot|joining>
                                                  a sweeper app (8731 to 8737); POST
                                                  /events runs one pass, as EventBridge
                                                  does in AWS
    uv run python tools/local-stack.py consumer <service>
                                                  a service's event consumer app on the port in
                                                  CONSUMER_PORTS (audits 8714, schedules 8715,
                                                  actions 8716, reports 8717,
                                                  notifications 8718, analytics 8719,
                                                  workflows 8725, media 8726,
                                                  platform 8728 for the audit trail;
                                                  emails go to
                                                  web/e2e/.stack/mail.jsonl)
    uv run python tools/local-stack.py internal platform
                                                  the platform's internal app on 127.0.0.1:8722
                                                  (places and people for actions, 006 plan A3)
    uv run python tools/local-stack.py internal audits
                                                  the audits internal app on 127.0.0.1:8721
                                                  (submitted audits for reports, 006 plan A4)
    uv run python tools/local-stack.py internal <schedules|actions|forms>
                                                  the schedules (8723), actions (8724) or
                                                  forms (8727) internal app (figures and
                                                  configuration health for analytics, 007,
                                                  009 T12)
    uv run python tools/local-stack.py internal analytics
                                                  the analytics internal app on 127.0.0.1:8729
                                                  (Copilot's read tools, 010 T7)
    uv run python tools/local-stack.py analytics  analytics service on 127.0.0.1:8709
    uv run python tools/local-stack.py public     the public API on 127.0.0.1:8740: the key
                                                  authorizer at /events and every service's
                                                  public app under /v1 (011 plan A13)
    uv run python tools/local-stack.py relay      every second, sends each outbox's pending
                                                  events to the consumers (005 plan A3)

Postgres comes from docker compose (`docker compose up -d`, port 5433) or
GETAUDITS_TEST_DATABASE_URL. Local only: throwaway passwords, nothing leaves this machine.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
PLATFORM_DIR = ROOT / "services" / "platform"
FORMS_DIR = ROOT / "services" / "forms"
SCHEDULES_DIR = ROOT / "services" / "schedules"
AUDITS_DIR = ROOT / "services" / "audits"
ACTIONS_DIR = ROOT / "services" / "actions"
REPORTS_DIR = ROOT / "services" / "reports"
NOTIFICATIONS_DIR = ROOT / "services" / "notifications"
ANALYTICS_DIR = ROOT / "services" / "analytics"
WORKFLOWS_DIR = ROOT / "services" / "workflows"
MEDIA_DIR = ROOT / "services" / "media"
COPILOT_DIR = ROOT / "services" / "copilot"
JOINING_DIR = ROOT / "services" / "joining"
STACK_DIR = ROOT / "web" / "e2e" / ".stack"
DEFAULT_ADMIN_URL = "postgresql://postgres:postgres@localhost:5433/getaudits"  # local compose only
DATABASE = "getaudits_e2e"
# The fake identity appends invitations here; the issuer reads it to sign invited people in.
INVITES = "invites.jsonl"
# 009 T30: the fake SMS sender appends each text message (with its code) here.
SMS = "sms.jsonl"
DATABASE_PATTERN = re.compile(r"(getaudits_e2e|ga_e2e_test_[0-9a-f]{8})")
# Same throwaway value as the platform tests: the role is cluster-wide, so both must agree.
APP_PASSWORD = "platform-app-local-test"  # noqa: S105 (local test cluster only)
FORMS_PASSWORD = "forms-app-local-test"  # noqa: S105 (same value as the forms tests)
SCHEDULES_PASSWORD = "schedules-app-local-test"  # noqa: S105 (same value as the schedules tests)
AUDITS_PASSWORD = "audits-app-local-test"  # noqa: S105 (same value as the audits tests)
ACTIONS_PASSWORD = "actions-app-local-test"  # noqa: S105 (same value as the actions tests)
REPORTS_PASSWORD = "reports-app-local-test"  # noqa: S105 (same value as the reports tests)
# Same value as the notifications tests.
NOTIFICATIONS_PASSWORD = "notifications-app-local-test"  # noqa: S105 (local test cluster only)
ANALYTICS_PASSWORD = "analytics-app-local-test"  # noqa: S105 (same value as the analytics tests)
WORKFLOWS_PASSWORD = "workflows-app-local-test"  # noqa: S105 (same value as the workflows tests)
MEDIA_PASSWORD = "media-app-local-test"  # noqa: S105 (same value as the media tests)
COPILOT_PASSWORD = "copilot-app-local-test"  # noqa: S105 (same value as the copilot tests)
JOINING_PASSWORD = "joining-app-local-test"  # noqa: S105 (same value as the joining tests)
# The platform's local access grant signer (003 plan A4); written fresh on every prepare.
ACCESS_KEY = "access-grant-key.pem"
# Attachments of local runs (005 plan A10): a folder and an HMAC secret, both made on prepare.
BLOBS = "blobs"
BLOBS_SECRET = "blobs-secret.txt"  # noqa: S105 (a file name; the secret is made on prepare)
ISSUER_PORT = 8701
PLATFORM_PORT = 8702
FORMS_PORT = 8703
SCHEDULES_PORT = 8704
AUDITS_PORT = 8705
# The actions, reports and notifications APIs (006 T29).
ACTIONS_PORT = 8706
REPORTS_PORT = 8707
NOTIFICATIONS_PORT = 8708
# The analytics API (feature 007).
ANALYTICS_PORT = 8709
# The workflows API (feature 009).
WORKFLOWS_PORT = 8710
# The media API (feature 009 T10).
MEDIA_PORT = 8711
# The copilot API (feature 010 T10), with the scripted model: nothing calls a real model here.
COPILOT_PORT = 8712
# The joining API (feature 033).
JOINING_PORT = 8713
# The scripted model's replies (`{"replies": [...]}`, used in turn); the end to end specs
# write it (010 T13).
COPILOT_SCRIPT = "copilot-script.json"
# Sweepers run as apps here; EventBridge starts them every 15 minutes in AWS, and the end to end
# specs post `/events` to run one pass (006 plan A13).
SWEEPER_PORTS = {
    "actions": 8731,
    "notifications": 8732,
    "workflows": 8733,
    "action-schedules": 8734,
    "webhooks": 8735,
    # Old conversations and expired uploads (010 T8); once a day in AWS.
    "copilot": 8736,
    # Reminds invited people before their link ends (033); once a day in AWS.
    "joining": 8737,
}
SWEEPER_APPS = {
    "actions": "getaudits_actions.reminders_app:app",
    "notifications": "getaudits_notifications.sweeper_app:app",
    # Escalates overdue approval levels (009 plan A6).
    "workflows": "getaudits_workflows.sweeper_app:app",
    # Raises the actions of due schedules (009 plan A14); every 15 minutes in AWS.
    "action-schedules": "getaudits_actions.schedules_app:app",
    # Sends due webhook deliveries (009 plan A15); every minute in AWS.
    "webhooks": "getaudits_notifications.webhooks_app:app",
    "copilot": "getaudits_copilot.sweeper_app:app",
    "joining": "getaudits_joining.sweeper_main:app",
}
# One consumer app per service that takes events (getaudits_shared.events.SERVICES).
CONSUMER_PORTS = {
    "audits": 8714,
    "schedules": 8715,
    "actions": 8716,
    "reports": 8717,
    "notifications": 8718,
    "analytics": 8719,
    "workflows": 8725,
    "media": 8726,
    # 009 T16: every module's activity log rows, into the platform's audit trail.
    "platform": 8728,
}
# Emails of the local stack (006 plan A19): one JSON line each, nothing is sent.
MAIL_FILE = "mail.jsonl"
# Where the local forms service sends new template requests (008 plan A5); never delivered.
SUPPORT_EMAIL = "support@getaudits.test"
# The browser's address of the stack (web/e2e/stack/config.mjs GATEWAY): links in emails.
GATEWAY_ORIGIN = "http://127.0.0.1:4300"
# 026: the services refuse what did not come through the gateway from one of its pages, as in AWS.
# The gateway (web/e2e/stack/gateway.mjs) adds this header value; it protects nothing real.
EDGE_SECRET = "local-stack-edge"  # noqa: S105 (local only, the gateway holds the same text)
EDGE_ENV = {
    "GETAUDITS_EDGE_SECRET": EDGE_SECRET,
    "GETAUDITS_EDGE_ORIGIN": GATEWAY_ORIGIN,
    "GETAUDITS_EDGE_PER_MINUTE": "6000",
}
# Internal apps one service calls on another (006 plan A1, A3).
PLATFORM_INTERNAL_PORT = 8722
# The audits internal app, which the reports consumer calls (006 plan A4, A16).
AUDITS_INTERNAL_PORT = 8721
# The schedules and actions internal apps, which the analytics API reads (007 plan A4).
SCHEDULES_INTERNAL_PORT = 8723
ACTIONS_INTERNAL_PORT = 8724
# The forms internal app, which analytics reads for configuration health (009 T12).
FORMS_INTERNAL_PORT = 8727
# The analytics internal app, which Copilot's read tools ask (010 T7).
ANALYTICS_INTERNAL_PORT = 8729
# The public API: the key authorizer and every public app in one process (011 plan A13).
PUBLIC_PORT = 8740
# The fake Razorpay (009 T19): the platform's billing calls and the checkout page it opens.
RAZORPAY_PORT = 8741
RAZORPAY_KEY_ID = "rzp_test_local"
RAZORPAY_KEY_SECRET = "razorpay-key-secret-local-test"  # noqa: S105 (local stack only)
RAZORPAY_WEBHOOK_SECRET = "razorpay-webhook-secret-local-test"  # noqa: S105 (local stack only)
# The repository's plans (022), with made-up ids for the fake Razorpay.
BILLING_PLANS = [
    {
        **plan,
        "cycles": {
            cycle: {
                "amountPaise": price["amountPaise"],
                "providerPlanId": f"plan_local_{plan['code']}_{cycle}",
            }
            for cycle, price in plan["cycles"].items()
        },
    }
    for plan in json.loads(
        (ROOT / "services/platform/src/getaudits_platform/plans.json").read_text(encoding="utf-8")
    )["plans"]
]
# Signs report links in the local stack only; AWS reads its own key (006 plan A16).
REPORT_LINK_KEY = "report-link-key-local-test"
# Signs third-party sign-in codes in the local stack only (006 plan A12).
THIRD_PARTY_SECRET = "third-party-secret-local-test"  # noqa: S105 (local stack only)
# Hashes the secrets in invitation links in the local stack only (033).
JOINING_LINK_KEY = "joining-link-key-local-stack-only-0001"
# Seals webhook secrets in the local stack only (009 plan A15): 32 bytes as 64 hex characters.
WEBHOOK_KEY = "6c6f63616c2d737461636b2d776562686f6f6b2d6b65792d6f6e6c792d746573"
# Outboxes the relay reads, each as its own service's app role, as the relay functions do.
RELAY_SCHEMAS = (
    "forms",
    "schedules",
    "audits",
    "actions",
    "reports",
    "workflows",
    "media",
    # 010 T10: the AI switch for the menu, the allowance warning and the activity log.
    "copilot",
    # 009 T16: their outboxes carry only the audit trail feed.
    "analytics",
    "notifications",
    "joining",
)
CLIENT_ID = "e2e-client"
SEED_PREFIX = "E2E"


def admin_url() -> str:
    return os.environ.get("GETAUDITS_TEST_DATABASE_URL", DEFAULT_ADMIN_URL)


def with_database(url: str, name: str, user: str | None = None, password: str | None = None) -> str:
    parsed = make_url(url).set(database=name)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def app_url(url: str, name: str) -> str:
    return with_database(url, name, "platform_app", APP_PASSWORD)


def forms_url(url: str, name: str) -> str:
    return with_database(url, name, "forms_app", FORMS_PASSWORD)


def schedules_url(url: str, name: str) -> str:
    return with_database(url, name, "schedules_app", SCHEDULES_PASSWORD)


def audits_url(url: str, name: str) -> str:
    return with_database(url, name, "audits_app", AUDITS_PASSWORD)


def actions_url(url: str, name: str) -> str:
    return with_database(url, name, "actions_app", ACTIONS_PASSWORD)


def reports_url(url: str, name: str) -> str:
    return with_database(url, name, "reports_app", REPORTS_PASSWORD)


def notifications_url(url: str, name: str) -> str:
    return with_database(url, name, "notifications_app", NOTIFICATIONS_PASSWORD)


def analytics_url(url: str, name: str) -> str:
    return with_database(url, name, "analytics_app", ANALYTICS_PASSWORD)


def workflows_url(url: str, name: str) -> str:
    return with_database(url, name, "workflows_app", WORKFLOWS_PASSWORD)


def media_url(url: str, name: str) -> str:
    return with_database(url, name, "media_app", MEDIA_PASSWORD)


def copilot_url(url: str, name: str) -> str:
    return with_database(url, name, "copilot_app", COPILOT_PASSWORD)


def joining_url(url: str, name: str) -> str:
    return with_database(url, name, "joining_app", JOINING_PASSWORD)


SERVICE_URLS = {
    "platform": app_url,
    "forms": forms_url,
    "schedules": schedules_url,
    "audits": audits_url,
    "actions": actions_url,
    "reports": reports_url,
    "notifications": notifications_url,
    "analytics": analytics_url,
    "workflows": workflows_url,
    "media": media_url,
    "copilot": copilot_url,
    "joining": joining_url,
}


def _upgrade(service_dir: Path, owner_url: str) -> None:
    cfg = Config(str(service_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(service_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", owner_url.replace("%", "%%"))
    command.upgrade(cfg, "head")


def _check_name(name: str) -> None:
    if not DATABASE_PATTERN.fullmatch(name):
        raise ValueError(f"{name!r} is not a stack database name; refusing to drop it")


def drop_database(url: str, name: str) -> None:
    _check_name(name)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


def prepare(url: str, name: str, out_dir: Path) -> dict[str, Any]:
    """Recreate the database, migrate it, seed two tenants and write seed.json and users.json."""
    _check_name(name)
    drop_database(url, name)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    owner_url = with_database(url, name)
    # Each service migrates its own schema in the one database, as in AWS (003 T17).
    _upgrade(PLATFORM_DIR, owner_url)
    _upgrade(FORMS_DIR, owner_url)
    _upgrade(SCHEDULES_DIR, owner_url)
    _upgrade(AUDITS_DIR, owner_url)
    _upgrade(ACTIONS_DIR, owner_url)
    _upgrade(REPORTS_DIR, owner_url)
    _upgrade(NOTIFICATIONS_DIR, owner_url)
    _upgrade(ANALYTICS_DIR, owner_url)
    _upgrade(WORKFLOWS_DIR, owner_url)
    _upgrade(MEDIA_DIR, owner_url)
    _upgrade(COPILOT_DIR, owner_url)
    _upgrade(JOINING_DIR, owner_url)
    with psycopg.connect(url, autocommit=True) as conn:
        for role, password in (
            ("platform_app", APP_PASSWORD),
            ("forms_app", FORMS_PASSWORD),
            ("schedules_app", SCHEDULES_PASSWORD),
            ("audits_app", AUDITS_PASSWORD),
            ("actions_app", ACTIONS_PASSWORD),
            ("reports_app", REPORTS_PASSWORD),
            ("notifications_app", NOTIFICATIONS_PASSWORD),
            ("analytics_app", ANALYTICS_PASSWORD),
            ("workflows_app", WORKFLOWS_PASSWORD),
            ("media_app", MEDIA_PASSWORD),
            ("copilot_app", COPILOT_PASSWORD),
            ("joining_app", JOINING_PASSWORD),
        ):
            conn.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                )
            )

    from getaudits_platform.seed import seed_demo

    # Tenant c is touched by no test but the first sign in one (008 T12): the others publish
    # checklists, which marks their tenant's get started done. Tenant d is the billing spec's
    # (009 T19): a seat limit it buys would refuse other specs' invitations on tenant a.
    seed = seed_demo(owner_url, prefix=SEED_PREFIX, letters=("a", "b", "c", "d"))
    # The second demo company plays GetAudits, and staff need a second step (033). The local
    # sign-in asks for no code.
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute(
            "UPDATE platform.users SET second_step_at = now() WHERE tenant_id = %s",
            (seed["b"]["tenant_id"],),
        )
    users = {
        person["sub"]: tenant["tenant_id"]
        for tenant in seed.values()
        for person in tenant["users"].values()
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "seed.json").write_text(json.dumps(seed, indent=2), encoding="utf-8")
    (out_dir / "users.json").write_text(json.dumps(users, indent=2), encoding="utf-8")
    (out_dir / INVITES).write_text("", encoding="utf-8")
    (out_dir / SMS).write_text("", encoding="utf-8")
    from getaudits_shared.access_grant import LocalSigner

    LocalSigner.write_new_key(out_dir / ACCESS_KEY)
    blobs = out_dir / BLOBS
    shutil.rmtree(blobs, ignore_errors=True)
    blobs.mkdir()
    (out_dir / BLOBS_SECRET).write_text(secrets.token_hex(32), encoding="utf-8")
    return seed


def platform_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    issuer = f"http://127.0.0.1:{ISSUER_PORT}"
    return {
        "GETAUDITS_DATABASE_URL": app_url(url, name),
        "GETAUDITS_REGION": "local",
        "GETAUDITS_COGNITO_ISSUER": issuer,
        "GETAUDITS_COGNITO_CLIENT_ID": CLIENT_ID,
        "GETAUDITS_JWKS_URL": f"{issuer}/.well-known/jwks.json",
        "GETAUDITS_IDENTITY": "fake",
        "GETAUDITS_FAKE_IDENTITY_LOG": str(stack_dir / INVITES),
        # 009 T30: mobile code sign-in on this machine; codes go to the SMS log, and code
        # sign-ins get their token from the fake issuer.
        "GETAUDITS_SMS": "fake",
        "GETAUDITS_FAKE_SMS_LOG": str(stack_dir / SMS),
        "GETAUDITS_FAKE_ISSUER_URL": issuer,
        "GETAUDITS_ACCESS_SIGNER": "local",
        "GETAUDITS_ACCESS_KEY_FILE": str(stack_dir / ACCESS_KEY),
        # 009 T19: billing against the fake Razorpay, which sends its webhooks back here.
        "GETAUDITS_RAZORPAY_KEY_ID": RAZORPAY_KEY_ID,
        "GETAUDITS_RAZORPAY_KEY_SECRET": RAZORPAY_KEY_SECRET,
        "GETAUDITS_RAZORPAY_WEBHOOK_SECRET": RAZORPAY_WEBHOOK_SECRET,
        "GETAUDITS_RAZORPAY_BASE_URL": f"http://127.0.0.1:{RAZORPAY_PORT}/v1",
        "GETAUDITS_BILLING_PLANS": json.dumps(BILLING_PLANS),
        # 027: the second demo company plays GetAudits; its Owner is the first product owner.
        "GETAUDITS_STAFF_TENANT": f"{SEED_PREFIX}B",
        "GETAUDITS_PUBLIC_ORIGIN": GATEWAY_ORIGIN,
        "GETAUDITS_MAIL_FILE": str(stack_dir / MAIL_FILE),
        "GETAUDITS_SUPPORT_EMAIL": SUPPORT_EMAIL,
        # 034: the key that hashes password links; this machine only.
        "GETAUDITS_SIGN_UP_HASH_KEY": "local-stack-hash-key-not-a-secret",
        **EDGE_ENV,
    }


def razorpay_args() -> list[str]:
    """The fake Razorpay's command line (009 T19)."""
    yearly = [
        price["providerPlanId"]
        for plan in BILLING_PLANS
        for cycle, price in plan["cycles"].items()
        if cycle == "yearly"
    ]
    return [
        "--port",
        str(RAZORPAY_PORT),
        "--key-id",
        RAZORPAY_KEY_ID,
        "--key-secret",
        RAZORPAY_KEY_SECRET,
        "--webhook-url",
        f"{GATEWAY_ORIGIN}/api/platform/billing/webhook",
        "--webhook-secret",
        RAZORPAY_WEBHOOK_SECRET,
        "--yearly-plans",
        ",".join(yearly),
        "--prices",
        ",".join(
            f"{price['providerPlanId']}={price['amountPaise']}"
            for plan in BILLING_PLANS
            for price in plan["cycles"].values()
        ),
    ]


def forms_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """Forms marks get started done on the platform's internal app (008 T4, plan A7), keeps
    template request files in the stack's folder and mails support to the mail file (T12)."""
    return {
        **_module_env(forms_url(url, name)),
        **_platform_invoke(),
        **_blobs_env(stack_dir),
        "GETAUDITS_MAIL_FILE": str(stack_dir / MAIL_FILE),
        "GETAUDITS_SUPPORT_EMAIL": SUPPORT_EMAIL,
    }


def schedules_env(url: str, name: str) -> dict[str, str]:
    return _module_env(schedules_url(url, name))


def audits_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """The audits service keeps attachments in the stack's folder, never in a bucket, and reads
    governance's location rules from the platform's internal app (009 T15, plan A10)."""
    return {
        **_module_env(audits_url(url, name)),
        **_platform_invoke(),
        # 019 plan A4: question picture links from the forms internal app.
        "GETAUDITS_FORMS_INVOKE_URL": f"http://127.0.0.1:{FORMS_INTERNAL_PORT}/invoke",
        "GETAUDITS_LOCAL_BLOBS_DIR": str(stack_dir / BLOBS),
        "GETAUDITS_LOCAL_BLOBS_SECRET": (stack_dir / BLOBS_SECRET)
        .read_text(encoding="utf-8")
        .strip(),
    }


def _blobs_env(stack_dir: Path) -> dict[str, str]:
    return {
        "GETAUDITS_LOCAL_BLOBS_DIR": str(stack_dir / BLOBS),
        "GETAUDITS_LOCAL_BLOBS_SECRET": (stack_dir / BLOBS_SECRET)
        .read_text(encoding="utf-8")
        .strip(),
    }


def consumer_env(url: str, name: str, service: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    env = {"GETAUDITS_DATABASE_URL": SERVICE_URLS[service](url, name)}
    if service in ("actions", "reports", "notifications", "workflows"):
        env["GETAUDITS_PLATFORM_INVOKE_URL"] = f"http://127.0.0.1:{PLATFORM_INTERNAL_PORT}/invoke"
    if service == "reports":
        # Reports reads the submitted audit, keeps PDFs in the stack's folder and fetches
        # photos from the audits API's local file route (006 T20).
        env.update(_blobs_env(stack_dir))
        env["GETAUDITS_AUDITS_INVOKE_URL"] = f"http://127.0.0.1:{AUDITS_INTERNAL_PORT}/invoke"
        env["GETAUDITS_REPORT_LINK_KEY"] = REPORT_LINK_KEY
        env["GETAUDITS_LOCAL_FILES_ORIGIN"] = f"http://127.0.0.1:{AUDITS_PORT}"
    if service == "analytics":
        # Analytics reads each submitted audit again to keep its copy (007 plan A8).
        env["GETAUDITS_AUDITS_INVOKE_URL"] = f"http://127.0.0.1:{AUDITS_INTERNAL_PORT}/invoke"
    if service == "media":
        # Reports go to the stack's folder; photos come through the owners' links, which the
        # gateway serves (009 T10).
        env.update(_media_files(stack_dir))
        env["GETAUDITS_LOCAL_FILES_ORIGIN"] = GATEWAY_ORIGIN
    if service == "notifications":
        # People come from the platform's internal app; emails go to a file (006 T24).
        env["GETAUDITS_MAIL_FILE"] = str(stack_dir / MAIL_FILE)
        env["GETAUDITS_PUBLIC_ORIGIN"] = GATEWAY_ORIGIN
    return env


def _platform_invoke() -> dict[str, str]:
    return {"GETAUDITS_PLATFORM_INVOKE_URL": f"http://127.0.0.1:{PLATFORM_INTERNAL_PORT}/invoke"}


def actions_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """Evidence in the stack's folder, people from the platform's internal app, third-party code
    emails to the mail file (006 T29)."""
    return {
        **_module_env(actions_url(url, name)),
        **_blobs_env(stack_dir),
        **_platform_invoke(),
        "GETAUDITS_THIRD_PARTY_SECRET": THIRD_PARTY_SECRET,
        "GETAUDITS_MAIL_FILE": str(stack_dir / MAIL_FILE),
    }


def reports_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """The same report store, link key and internal apps as the reports consumer (006 T29)."""
    consumer = consumer_env(url, name, "reports", stack_dir)
    consumer.pop("GETAUDITS_DATABASE_URL")
    return {**_module_env(reports_url(url, name)), **consumer}


def notifications_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """People from the platform's internal app and emails to the mail file (006 T29)."""
    return {
        **_module_env(notifications_url(url, name)),
        **_platform_invoke(),
        "GETAUDITS_MAIL_FILE": str(stack_dir / MAIL_FILE),
        "GETAUDITS_WEBHOOK_KEY": WEBHOOK_KEY,
    }


def sweeper_env(url: str, name: str, service: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """The notifications sweeper sends like its consumer, and the webhook sweeper too, with the
    key that opens webhook secrets; the action schedules sweeper reads places and people from the
    platform; the reminders sweeper only needs its database (it writes to the actions outbox)."""
    if service == "notifications":
        return consumer_env(url, name, service, stack_dir)
    if service == "webhooks":
        return {
            **consumer_env(url, name, "notifications", stack_dir),
            "GETAUDITS_WEBHOOK_KEY": WEBHOOK_KEY,
        }
    if service == "action-schedules":
        return {"GETAUDITS_DATABASE_URL": actions_url(url, name), **_platform_invoke()}
    if service == "copilot":
        # Deletes expired uploads from the stack's folder (010 T8).
        return {"GETAUDITS_DATABASE_URL": copilot_url(url, name), **_blobs_env(stack_dir)}
    if service == "joining":
        return joining_env(url, name, stack_dir)
    return {"GETAUDITS_DATABASE_URL": SERVICE_URLS[service](url, name)}


def audits_internal_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    return {"GETAUDITS_DATABASE_URL": audits_url(url, name), **_blobs_env(stack_dir)}


def platform_internal_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """The fake identity's log tells the API which accounts were made here (033 T3)."""
    return {
        "GETAUDITS_DATABASE_URL": app_url(url, name),
        "GETAUDITS_IDENTITY": "fake",
        "GETAUDITS_FAKE_IDENTITY_LOG": str(stack_dir / INVITES),
        "GETAUDITS_STAFF_TENANT": f"{SEED_PREFIX}B",
    }


def joining_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """Accounts from the platform's internal app and invitation emails to the mail file (033)."""
    return {
        **_module_env(joining_url(url, name)),
        **_platform_invoke(),
        "GETAUDITS_JOINING_LINK_KEY": JOINING_LINK_KEY,
        "GETAUDITS_PUBLIC_ORIGIN": GATEWAY_ORIGIN,
        "GETAUDITS_MAIL_FILE": str(stack_dir / MAIL_FILE),
    }


def internal_env(url: str, name: str, service: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """The schedules, actions or forms internal app, as its own service's app role (007 T24,
    009 T12). The
    actions one signs links to evidence for the media gallery (009 T7)."""
    env = {"GETAUDITS_DATABASE_URL": SERVICE_URLS[service](url, name)}
    if service in ("actions", "forms"):
        # The forms one signs links to question pictures for the audit run (019 plan A4).
        env.update(_blobs_env(stack_dir))
    return env


def analytics_env(url: str, name: str) -> dict[str, str]:
    """The analytics API reads the other services through their internal apps (007 plan A4)."""
    invoke = "http://127.0.0.1:{}/invoke"
    return {
        **_module_env(analytics_url(url, name)),
        "GETAUDITS_AUDITS_INVOKE_URL": invoke.format(AUDITS_INTERNAL_PORT),
        "GETAUDITS_SCHEDULES_INVOKE_URL": invoke.format(SCHEDULES_INTERNAL_PORT),
        "GETAUDITS_ACTIONS_INVOKE_URL": invoke.format(ACTIONS_INTERNAL_PORT),
        "GETAUDITS_PLATFORM_INVOKE_URL": invoke.format(PLATFORM_INTERNAL_PORT),
        "GETAUDITS_FORMS_INVOKE_URL": invoke.format(FORMS_INTERNAL_PORT),
    }


def workflows_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """Approvers from the platform's internal app and signatures in the stack's folder (009)."""
    return {
        **_module_env(workflows_url(url, name)),
        **_platform_invoke(),
        **_blobs_env(stack_dir),
    }


def _media_files(stack_dir: Path) -> dict[str, str]:
    invoke = "http://127.0.0.1:{}/invoke"
    return {
        **_blobs_env(stack_dir),
        "GETAUDITS_AUDITS_INVOKE_URL": invoke.format(AUDITS_INTERNAL_PORT),
        "GETAUDITS_ACTIONS_INVOKE_URL": invoke.format(ACTIONS_INTERNAL_PORT),
    }


def media_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """File links from the audits and actions internal apps and report PDFs in the stack's
    folder (009 T10)."""
    return {**_module_env(media_url(url, name)), **_media_files(stack_dir)}


def analytics_internal_env(url: str, name: str) -> dict[str, str]:
    """Copilot's read tools (010 T7): the analytics app role, the platform's access grant keys
    for the forwarded grant, and the platform and schedules internal apps."""
    invoke = "http://127.0.0.1:{}/invoke"
    return {
        **_module_env(analytics_url(url, name)),
        "GETAUDITS_PLATFORM_INVOKE_URL": invoke.format(PLATFORM_INTERNAL_PORT),
        "GETAUDITS_SCHEDULES_INVOKE_URL": invoke.format(SCHEDULES_INTERNAL_PORT),
    }


def copilot_env(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, str]:
    """The scripted model (never a real one), uploads in the stack's folder and figures from the
    analytics internal app (010 T10)."""
    env = {
        **_module_env(copilot_url(url, name)),
        **_blobs_env(stack_dir),
        "GETAUDITS_AI_BACKEND": "scripted",
        "GETAUDITS_ANALYTICS_INVOKE_URL": f"http://127.0.0.1:{ANALYTICS_INTERNAL_PORT}/invoke",
    }
    script = stack_dir / COPILOT_SCRIPT
    if script.exists():
        env["GETAUDITS_AI_SCRIPT_FILE"] = str(script)
    return env


def public_envs(url: str, name: str, stack_dir: Path = STACK_DIR) -> dict[str, dict[str, str]]:
    """Each public app's settings, as its product app has them (011 plan A4, A13). The schedules
    public app also resolves picks through the platform and audits internal apps (plan A15)."""
    return {
        "platform": platform_env(url, name, stack_dir),
        "audits": audits_env(url, name, stack_dir),
        "actions": actions_env(url, name, stack_dir),
        "schedules": {
            **schedules_env(url, name),
            **_platform_invoke(),
            "GETAUDITS_AUDITS_INVOKE_URL": f"http://127.0.0.1:{AUDITS_INTERNAL_PORT}/invoke",
        },
        "analytics": analytics_env(url, name),
    }


def _settings_under(env: dict[str, str], make: Any) -> Any:
    """Settings read from `env` alone, leaving the process environment as it was."""
    saved = dict(os.environ)
    # Drop the parent shell's GETAUDITS_* first, so only `env` configures the app (CodeAnt on
    # #403).
    for name in [n for n in os.environ if n.startswith("GETAUDITS_")]:
        del os.environ[name]
    os.environ.update(env)
    try:
        return make()
    finally:
        os.environ.clear()
        os.environ.update(saved)


def public_stack(url: str, name: str, stack_dir: Path = STACK_DIR) -> Any:
    """The local stand-in for API Gateway's targets: one ASGI app that sends `/events` and
    `/health` to the authorizer and each `/v1` path to the service that owns it (plan A4)."""
    from contextlib import AsyncExitStack

    from getaudits_actions.public_app import create_actions_public_app
    from getaudits_actions.settings import ActionsSettings
    from getaudits_analytics.public_app import create_analytics_public_app
    from getaudits_analytics.settings import AnalyticsSettings
    from getaudits_audits.public_app import create_audits_public_app
    from getaudits_audits.settings import AuditsSettings
    from getaudits_platform.authorizer import service_for
    from getaudits_platform.authorizer_app import create_authorizer_app
    from getaudits_platform.public_app import create_platform_public_app
    from getaudits_platform.settings import PlatformSettings
    from getaudits_schedules.public_app import create_schedules_public_app
    from getaudits_schedules.settings import SchedulesSettings

    envs = public_envs(url, name, stack_dir)
    makers = {
        "platform": (PlatformSettings, create_platform_public_app),
        "audits": (AuditsSettings, create_audits_public_app),
        "actions": (ActionsSettings, create_actions_public_app),
        "schedules": (SchedulesSettings, create_schedules_public_app),
        "analytics": (AnalyticsSettings, create_analytics_public_app),
    }
    apps = {
        service: factory(_settings_under(envs[service], settings))
        for service, (settings, factory) in makers.items()
    }
    authorizer = create_authorizer_app(_settings_under(envs["platform"], PlatformSettings))

    async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            async with AsyncExitStack() as stack:
                await receive()
                try:
                    for each in (authorizer, *apps.values()):
                        await stack.enter_async_context(each.router.lifespan_context(each))
                except Exception as exc:
                    await send({"type": "lifespan.startup.failed", "message": repr(exc)})
                    return
                await send({"type": "lifespan.startup.complete"})
                await receive()
            await send({"type": "lifespan.shutdown.complete"})
            return
        path = scope.get("path", "")
        if path in ("/events", "/health"):
            target = authorizer
        elif path == "/v1/openapi.json":
            target = apps["platform"]
        else:
            target = apps.get(service_for(path) or "")
        if target is None:
            body = b'{"error": {"code": "not_found", "message": "No such route",'
            body += b' "details": null, "requestId": null}}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 404,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return
        await target(scope, receive, send)

    return app


def consumer_urls() -> dict[str, str]:
    return {service: f"http://127.0.0.1:{port}/events" for service, port in CONSUMER_PORTS.items()}


def relay_targets(url: str, name: str) -> list[tuple[str, str]]:
    return [(schema, SERVICE_URLS[schema](url, name)) for schema in RELAY_SCHEMAS]


async def _relay_all(url: str, name: str, interval: float = 1.0) -> None:
    from getaudits_shared.relay import HttpTransport, relay_forever

    transport = HttpTransport(consumer_urls())
    await asyncio.gather(
        *(
            relay_forever(db, [schema], transport, interval)
            for schema, db in relay_targets(url, name)
        )
    )


def _module_env(database_url: str) -> dict[str, str]:
    """A module service: its own app role, and the platform's access grant keys (ADR-005)."""
    issuer = f"http://127.0.0.1:{ISSUER_PORT}"
    return {
        "GETAUDITS_DATABASE_URL": database_url,
        "GETAUDITS_REGION": "local",
        "GETAUDITS_COGNITO_ISSUER": issuer,
        "GETAUDITS_COGNITO_CLIENT_ID": CLIENT_ID,
        "GETAUDITS_JWKS_URL": f"{issuer}/.well-known/jwks.json",
        "GETAUDITS_ACCESS_JWKS_URL": (
            f"http://127.0.0.1:{PLATFORM_PORT}/api/platform/access-keys.json"
        ),
        **EDGE_ENV,
    }


def _run(args: list[str], env: dict[str, str] | None = None) -> int:
    try:
        return subprocess.run(args, env={**os.environ, **(env or {})}, check=False).returncode  # noqa: S603 (fixed local commands)
    except KeyboardInterrupt:
        return 0


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "prepare":
        seed = prepare(admin_url(), DATABASE, STACK_DIR)
        print(
            f"database {DATABASE} ready with tenants {', '.join(t['code'] for t in seed.values())}"
        )
        return 0
    if cmd == "issuer":
        users = STACK_DIR / "users.json"
        if not users.exists():
            print("Run `local-stack.py prepare` first.")
            return 2
        return _run(
            [
                sys.executable,
                "-m",
                "getaudits_shared.testing.fake_issuer",
                "--port",
                str(ISSUER_PORT),
                "--users",
                str(users),
                "--client-id",
                CLIENT_ID,
                "--invites",
                str(STACK_DIR / INVITES),
            ]
        )
    if cmd == "razorpay":
        return _run(
            [sys.executable, "-m", "getaudits_shared.testing.fake_razorpay", *razorpay_args()]
        )
    if cmd == "platform":
        return serve(
            "getaudits_platform.main:app", PLATFORM_PORT, platform_env(admin_url(), DATABASE)
        )
    if cmd == "forms":
        return serve("getaudits_forms.main:app", FORMS_PORT, forms_env(admin_url(), DATABASE))
    if cmd == "schedules":
        return serve(
            "getaudits_schedules.main:app", SCHEDULES_PORT, schedules_env(admin_url(), DATABASE)
        )
    if cmd == "audits":
        return serve("getaudits_audits.main:app", AUDITS_PORT, audits_env(admin_url(), DATABASE))
    if cmd == "actions":
        return serve("getaudits_actions.main:app", ACTIONS_PORT, actions_env(admin_url(), DATABASE))
    if cmd == "reports":
        return serve("getaudits_reports.main:app", REPORTS_PORT, reports_env(admin_url(), DATABASE))
    if cmd == "notifications":
        return serve(
            "getaudits_notifications.main:app",
            NOTIFICATIONS_PORT,
            notifications_env(admin_url(), DATABASE),
        )
    if cmd == "analytics":
        return serve(
            "getaudits_analytics.main:app", ANALYTICS_PORT, analytics_env(admin_url(), DATABASE)
        )
    if cmd == "workflows":
        return serve(
            "getaudits_workflows.main:app", WORKFLOWS_PORT, workflows_env(admin_url(), DATABASE)
        )
    if cmd == "media":
        return serve("getaudits_media.main:app", MEDIA_PORT, media_env(admin_url(), DATABASE))
    if cmd == "copilot":
        return serve("getaudits_copilot.main:app", COPILOT_PORT, copilot_env(admin_url(), DATABASE))
    if cmd == "joining":
        return serve("getaudits_joining.main:app", JOINING_PORT, joining_env(admin_url(), DATABASE))
    if cmd == "sweeper" and len(argv) > 2 and argv[2] in SWEEPER_PORTS:
        service = argv[2]
        return serve(
            SWEEPER_APPS[service],
            SWEEPER_PORTS[service],
            sweeper_env(admin_url(), DATABASE, service),
        )
    if cmd == "consumer" and len(argv) > 2 and argv[2] in CONSUMER_PORTS:
        service = argv[2]
        return serve(
            f"getaudits_{service}.consumer_app:app",
            CONSUMER_PORTS[service],
            consumer_env(admin_url(), DATABASE, service),
        )
    if cmd == "internal" and argv[2:] == ["platform"]:
        return serve(
            "getaudits_platform.internal_app:app",
            PLATFORM_INTERNAL_PORT,
            platform_internal_env(admin_url(), DATABASE),
        )
    if cmd == "internal" and argv[2:] == ["audits"]:
        return serve(
            "getaudits_audits.internal_app:app",
            AUDITS_INTERNAL_PORT,
            audits_internal_env(admin_url(), DATABASE),
        )
    if cmd == "internal" and argv[2:] == ["analytics"]:
        return serve(
            "getaudits_analytics.internal_app:app",
            ANALYTICS_INTERNAL_PORT,
            analytics_internal_env(admin_url(), DATABASE),
        )
    internal_ports = {
        "schedules": SCHEDULES_INTERNAL_PORT,
        "actions": ACTIONS_INTERNAL_PORT,
        "forms": FORMS_INTERNAL_PORT,
    }
    if cmd == "internal" and len(argv) == 3 and argv[2] in internal_ports:
        service = argv[2]
        return serve(
            f"getaudits_{service}.internal_app:app",
            internal_ports[service],
            internal_env(admin_url(), DATABASE, service),
        )
    if cmd == "public":
        return serve(public_stack(admin_url(), DATABASE), PUBLIC_PORT, {})
    if cmd == "relay":
        import logging

        logging.basicConfig(level=logging.INFO)
        # The end to end config waits for this line (the relay has no port of its own).
        print("relay started", flush=True)
        try:
            asyncio.run(_relay_all(admin_url(), DATABASE), loop_factory=asyncio.SelectorEventLoop)
        except KeyboardInterrupt:
            return 0
        return 0
    print(__doc__)
    return 2


def serve(app: Any, port: int, env: dict[str, str]) -> int:
    """Runs a service on a selector event loop.

    psycopg's async mode cannot use the Proactor loop that uvicorn picks on Windows, so the
    server is started here with an explicit selector loop. Lambda runs on Linux and is not
    affected.
    """
    import uvicorn

    os.environ.update(env)
    config = uvicorn.Config(app, host="127.0.0.1", port=port)
    try:
        asyncio.run(uvicorn.Server(config).serve(), loop_factory=asyncio.SelectorEventLoop)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
