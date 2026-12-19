"""Local stack for the end to end suite (task T24; plan, Local development).

    uv run python tools/local-stack.py prepare    fresh database `getaudits_e2e`, migrated and
                                                  seeded; writes web/e2e/.stack/{seed,users}.json
    uv run python tools/local-stack.py issuer     fake token issuer on 127.0.0.1:8701
    uv run python tools/local-stack.py platform   platform service (uvicorn) on 127.0.0.1:8702
    uv run python tools/local-stack.py forms      forms service (uvicorn) on 127.0.0.1:8703
    uv run python tools/local-stack.py schedules  schedules service (uvicorn) on 127.0.0.1:8704

Postgres comes from docker compose (`docker compose up -d`, port 5433) or
GETAUDITS_TEST_DATABASE_URL. Local only: throwaway passwords, nothing leaves this machine.
"""

from __future__ import annotations

import json
import os
import re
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
STACK_DIR = ROOT / "web" / "e2e" / ".stack"
DEFAULT_ADMIN_URL = "postgresql://postgres:postgres@localhost:5433/getaudits"  # local compose only
DATABASE = "getaudits_e2e"
# The fake identity appends invitations here; the issuer reads it to sign invited people in.
INVITES = "invites.jsonl"
DATABASE_PATTERN = re.compile(r"(getaudits_e2e|ga_e2e_test_[0-9a-f]{8})")
# Same throwaway value as the platform tests: the role is cluster-wide, so both must agree.
APP_PASSWORD = "platform-app-local-test"  # noqa: S105 (local test cluster only)
FORMS_PASSWORD = "forms-app-local-test"  # noqa: S105 (same value as the forms tests)
SCHEDULES_PASSWORD = "schedules-app-local-test"  # noqa: S105 (same value as the schedules tests)
# The platform's local access grant signer (003 plan A4); written fresh on every prepare.
ACCESS_KEY = "access-grant-key.pem"
ISSUER_PORT = 8701
PLATFORM_PORT = 8702
FORMS_PORT = 8703
SCHEDULES_PORT = 8704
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
    with psycopg.connect(url, autocommit=True) as conn:
        for role, password in (
            ("platform_app", APP_PASSWORD),
            ("forms_app", FORMS_PASSWORD),
            ("schedules_app", SCHEDULES_PASSWORD),
        ):
            conn.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                )
            )

    from getaudits_platform.seed import seed_demo

    seed = seed_demo(owner_url, prefix=SEED_PREFIX)
    users = {
        person["sub"]: tenant["tenant_id"]
        for tenant in seed.values()
        for person in tenant["users"].values()
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "seed.json").write_text(json.dumps(seed, indent=2), encoding="utf-8")
    (out_dir / "users.json").write_text(json.dumps(users, indent=2), encoding="utf-8")
    (out_dir / INVITES).write_text("", encoding="utf-8")
    from getaudits_shared.access_grant import LocalSigner

    LocalSigner.write_new_key(out_dir / ACCESS_KEY)
    return seed


def platform_env(url: str, name: str) -> dict[str, str]:
    issuer = f"http://127.0.0.1:{ISSUER_PORT}"
    return {
        "GETAUDITS_DATABASE_URL": app_url(url, name),
        "GETAUDITS_REGION": "local",
        "GETAUDITS_COGNITO_ISSUER": issuer,
        "GETAUDITS_COGNITO_CLIENT_ID": CLIENT_ID,
        "GETAUDITS_JWKS_URL": f"{issuer}/.well-known/jwks.json",
        "GETAUDITS_IDENTITY": "fake",
        "GETAUDITS_FAKE_IDENTITY_LOG": str(STACK_DIR / INVITES),
        "GETAUDITS_ACCESS_SIGNER": "local",
        "GETAUDITS_ACCESS_KEY_FILE": str(STACK_DIR / ACCESS_KEY),
    }


def forms_env(url: str, name: str) -> dict[str, str]:
    return _module_env(forms_url(url, name))


def schedules_env(url: str, name: str) -> dict[str, str]:
    return _module_env(schedules_url(url, name))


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
    print(__doc__)
    return 2


def serve(app: str, port: int, env: dict[str, str]) -> int:
    """Runs a service on a selector event loop.

    psycopg's async mode cannot use the Proactor loop that uvicorn picks on Windows, so the
    server is started here with an explicit selector loop. Lambda runs on Linux and is not
    affected.
    """
    import asyncio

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
