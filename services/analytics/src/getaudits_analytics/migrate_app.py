"""Migration app for the analytics migration function (007 T7; same contract as actions).

The migration function runs this app from the analytics image behind the Lambda Web Adapter,
which needs a web server as the command. The pipeline invokes the function; the adapter posts the
event to /events; the app upgrades the analytics schema to head, then sets the analytics_app
password from the app secret so the RDS Proxy can sign in with it. It is never part of the API.

An event `{"op": "backfill", "tenant_id": ..., "next": null}` runs one slice of a tenant's
backfill instead (007 T15, plan A15) as the app role, and answers `next` to resume from until it
is null (docs/runbook.md). It needs GETAUDITS_DATABASE_URL and the audits and actions functions.

    uvicorn getaudits_analytics.migrate_app:app   settings from the environment:
      GETAUDITS_MIGRATION_DATABASE_URL   owner connection (writer endpoint, master secret)
      GETAUDITS_APP_PASSWORD             analytics_app password (app secret)
      GETAUDITS_MIGRATIONS_DIR           Alembic folder (the image copies it to /app/migrations)
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Annotated, Any, Literal

import psycopg
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from fastapi import Body, FastAPI
from fastapi.responses import JSONResponse
from getaudits_shared.db import make_pool
from psycopg import sql
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from sqlalchemy import create_engine, pool

from getaudits_analytics.backfill import Cursor, backfill_tenant
from getaudits_analytics.internal import Transport, transport_for

log = logging.getLogger("getaudits_analytics.migrate")
DEFAULT_MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def run_migrations(database_url: str, app_password: str, migrations_dir: Path) -> str:
    """Upgrade to head, set the app role's password, and return the current revision."""
    if not app_password:
        raise ValueError("the analytics_app password is not set")
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("ALTER ROLE analytics_app PASSWORD {}").format(sql.Literal(app_password))
        )
    engine = create_engine(
        database_url.replace("postgresql://", "postgresql+psycopg://", 1), poolclass=pool.NullPool
    )
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"version_table_schema": "analytics"})
        return context.get_current_revision() or ""


BACKFILL_SECONDS = 240  # one slice; the function's limit is 5 minutes


class BackfillEvent(BaseModel):
    """`{"op": "backfill", "tenant_id": ..., "next": <cursor or null>}` (plan A15)."""

    model_config = ConfigDict(extra="forbid")

    op: Literal["backfill"]
    tenant_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    next: Cursor | None = None


def run_backfill(
    url: str, audits: Transport | None, actions: Transport | None, event: BackfillEvent
) -> dict[str, Any]:
    """One slice of a tenant's backfill as the app role; `next` says where to resume."""

    async def main() -> dict[str, Any]:
        pool = make_pool(conninfo=url, min_size=1, max_size=1)
        await pool.open()
        try:
            return await backfill_tenant(
                pool,
                event.tenant_id,
                audits,
                actions,
                start=event.next,
                deadline=time.monotonic() + BACKFILL_SECONDS,
            )
        finally:
            await pool.close()

    return asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)


def create_migrate_app(
    *,
    database_url: str | None = None,
    app_password: str | None = None,
    migrations_dir: Path | None = None,
    backfill_database_url: str | None = None,
    audits: Transport | None = None,
    actions: Transport | None = None,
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

    app = FastAPI(title="GetAudits analytics migrations", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    env = os.environ.get
    backfill_url = (
        backfill_database_url
        if backfill_database_url is not None
        else env("GETAUDITS_DATABASE_URL", "")
    )
    audits_transport = audits or transport_for(
        env("GETAUDITS_AUDITS_FUNCTION"), env("GETAUDITS_AUDITS_INVOKE_URL")
    )
    actions_transport = actions or transport_for(
        env("GETAUDITS_ACTIONS_FUNCTION"), env("GETAUDITS_ACTIONS_INVOKE_URL")
    )

    def backfill(body: dict[str, Any]) -> Any:
        if not backfill_url:
            return JSONResponse(
                status_code=500, content={"status": "failed", "error": "backfill is not configured"}
            )
        try:
            event = BackfillEvent.model_validate(body)
        except ValidationError:
            return JSONResponse(
                status_code=400,
                content={"status": "failed", "error": "a backfill needs op, tenant_id and next"},
            )
        try:
            result = run_backfill(backfill_url, audits_transport, actions_transport, event)
        except Exception:
            log.exception("backfill failed")
            return JSONResponse(
                status_code=500,
                content={"status": "failed", "error": "backfill failed; see the function log"},
            )
        log.info("backfill of %s: %s", event.tenant_id, result)
        return {"status": "ok", **result}

    @app.post("/events")
    def migrate(body: Annotated[dict[str, Any] | None, Body()] = None) -> Any:
        if body and body.get("op") == "backfill":
            return backfill(body)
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
