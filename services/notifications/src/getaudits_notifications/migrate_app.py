"""Migration app for the notifications migration function (006 T23; same contract as actions).

The migration function runs this app from the notifications image behind the Lambda Web Adapter,
which needs a web server as the command. The pipeline invokes the function; the adapter posts the
event to /events; the app upgrades the notifications schema to head, then sets the notifications_app
password from the app secret so the RDS Proxy can sign in with it. It is never part of the API.

    uvicorn getaudits_notifications.migrate_app:app   settings from the environment:
      GETAUDITS_MIGRATION_DATABASE_URL   owner connection (writer endpoint, master secret)
      GETAUDITS_APP_PASSWORD             notifications_app password (app secret)
      GETAUDITS_MIGRATIONS_DIR           Alembic folder (the image copies it to /app/migrations)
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
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from psycopg import sql
from sqlalchemy import create_engine, pool

log = logging.getLogger("getaudits_notifications.migrate")
DEFAULT_MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def run_migrations(database_url: str, app_password: str, migrations_dir: Path) -> str:
    """Upgrade to head, set the app role's password, and return the current revision."""
    if not app_password:
        raise ValueError("the notifications_app password is not set")
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("ALTER ROLE notifications_app PASSWORD {}").format(sql.Literal(app_password))
        )
    engine = create_engine(
        database_url.replace("postgresql://", "postgresql+psycopg://", 1), poolclass=pool.NullPool
    )
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"version_table_schema": "notifications"}
        )
        return context.get_current_revision() or ""


def create_migrate_app(
    *,
    database_url: str | None = None,
    app_password: str | None = None,
    migrations_dir: Path | None = None,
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

    app = FastAPI(title="GetAudits notifications migrations", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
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
