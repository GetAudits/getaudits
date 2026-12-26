"""Migration app for the migration function (plan, AWS resources: platform stack; FR-001-20).

The migration function runs this app from the service image behind the Lambda Web Adapter,
which needs a web server as the command. The pipeline invokes the function; the adapter posts
the event to /events; the app upgrades the schema to head, then sets the platform_app password
from the app secret so the RDS Proxy can sign in with it. It is never part of the API.

An operator event `{"action": "provision-tenant", "name", "code", "owner": {"email",
"first_name", "last_name"}}` creates a tenant and its first Owner instead (feature 013,
`getaudits_platform.provision`); the Owner gets a Cognito invite by email.

`{"action": "reset-second-step", "tenant": "<code>", "email", "by"}` is for an organisation's only
Owner who lost their phone (feature 031; runbook, A lost phone).

    uvicorn getaudits_platform.migrate_app:app      settings from the environment:
      GETAUDITS_MIGRATION_DATABASE_URL   owner connection (writer endpoint, master secret)
      GETAUDITS_APP_PASSWORD             platform_app password (app secret)
      GETAUDITS_MIGRATIONS_DIR           Alembic folder (the image copies it to /app/migrations)
      GETAUDITS_USER_POOL_ID             user pool for Owner invites (provisioning only)
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import psycopg
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from psycopg import sql
from sqlalchemy import create_engine, pool

from getaudits_platform.identity import CognitoIdentity, IdentityError, IdentityProvider
from getaudits_platform.provision import ProvisionError, ProvisionRequest, provision_tenant
from getaudits_platform.support import SupportError, reset_second_step

log = logging.getLogger("getaudits_platform.migrate")
DEFAULT_MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def run_migrations(database_url: str, app_password: str, migrations_dir: Path) -> str:
    """Upgrade to head, set the app role's password, and return the current revision."""
    if not app_password:
        raise ValueError("the platform_app password is not set")
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("ALTER ROLE platform_app PASSWORD {}").format(sql.Literal(app_password))
        )
    engine = create_engine(
        database_url.replace("postgresql://", "postgresql+psycopg://", 1), poolclass=pool.NullPool
    )
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"version_table_schema": "platform"})
        return context.get_current_revision() or ""


def create_migrate_app(
    *,
    database_url: str | None = None,
    app_password: str | None = None,
    migrations_dir: Path | None = None,
    identity: IdentityProvider | None = None,
) -> FastAPI:
    url = (
        database_url
        if database_url is not None
        else os.environ.get("GETAUDITS_MIGRATION_DATABASE_URL", "")
    )
    password = (
        app_password if app_password is not None else os.environ.get("GETAUDITS_APP_PASSWORD", "")
    )
    folder = migrations_dir or Path(os.environ.get("GETAUDITS_MIGRATIONS_DIR", DEFAULT_MIGRATIONS))

    def owner_identity() -> IdentityProvider | None:
        if identity is not None:
            return identity
        pool_id = os.environ.get("GETAUDITS_USER_POOL_ID", "")
        if not pool_id:
            return None
        import boto3

        return CognitoIdentity(boto3.client("cognito-idp"), pool_id)

    def provision(event: dict[str, Any]) -> Any:
        provider = owner_identity()
        if provider is None:
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "GETAUDITS_USER_POOL_ID is not set"},
            )
        try:
            created = provision_tenant(url, provider, ProvisionRequest.from_event(event))
        except ProvisionError as exc:
            return JSONResponse(
                status_code=400, content={"status": "failed", "error": exc.code, "detail": str(exc)}
            )
        except IdentityError as exc:
            return JSONResponse(status_code=502, content={"status": "failed", "error": exc.code})
        except Exception:
            log.exception("provisioning failed")
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "provisioning failed; see the function log"},
            )
        log.info("provisioned tenant %s", created["tenant_id"])
        return {"status": "ok", **created}

    def second_step(event: dict[str, Any]) -> Any:
        tenant, email, by = (str(event.get(k) or "") for k in ("tenant", "email", "by"))
        try:
            ended = reset_second_step(url, tenant, email, by)
        except SupportError as exc:
            return JSONResponse(status_code=400, content={"status": "failed", "error": str(exc)})
        except Exception:
            log.exception("a second step was not reset")
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "not reset; see the function log"},
            )
        return {"status": "ok", "sessions_ended": ended}

    app = FastAPI(title="GetAudits platform migrations", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    async def events(request: Request) -> Any:
        try:
            event = await request.json()
        except ValueError:
            event = {}
        if isinstance(event, dict) and event.get("action") == "provision-tenant":
            return await run_in_threadpool(provision, event)
        if isinstance(event, dict) and event.get("action") == "reset-second-step":
            return await run_in_threadpool(second_step, event)
        if isinstance(event, dict) and event.get("action") not in (None, "migrate"):
            return JSONResponse(
                status_code=400, content={"status": "failed", "error": "unknown action"}
            )
        return await run_in_threadpool(migrate)

    def migrate() -> Any:
        try:
            revision = run_migrations(url, password, folder)
        except ValueError as exc:
            return JSONResponse(status_code=500, content={"status": "failed", "error": str(exc)})
        except Exception:
            # Logged with the traceback in CloudWatch; the answer carries no connection details.
            log.exception("migration failed")
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "migration failed; see the function log"},
            )
        log.info("migrated to %s", revision)
        return {"status": "ok", "revision": revision}

    return app


app = create_migrate_app()
