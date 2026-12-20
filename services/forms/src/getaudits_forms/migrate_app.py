"""Migration app for the forms migration function (003 T16, plan A11; same contract as platform).

The migration function runs this app from the forms image behind the Lambda Web Adapter, which
needs a web server as the command. The pipeline invokes the function; the adapter posts the
event to /events; the app upgrades the forms schema to head, then sets the forms_app password
from the app secret so the RDS Proxy can sign in with it. It is never part of the API.

    uvicorn getaudits_forms.migrate_app:app      settings from the environment:
      GETAUDITS_MIGRATION_DATABASE_URL   owner connection (writer endpoint, master secret)
      GETAUDITS_APP_PASSWORD             forms_app password (app secret)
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
from fastapi import Body, FastAPI
from fastapi.responses import JSONResponse
from psycopg import sql
from sqlalchemy import create_engine, pool

log = logging.getLogger("getaudits_forms.migrate")
DEFAULT_MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def run_migrations(database_url: str, app_password: str, migrations_dir: Path) -> str:
    """Upgrade to head, set the app role's password, and return the current revision."""
    if not app_password:
        raise ValueError("the forms_app password is not set")
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(sql.SQL("ALTER ROLE forms_app PASSWORD {}").format(sql.Literal(app_password)))
    engine = create_engine(
        database_url.replace("postgresql://", "postgresql+psycopg://", 1), poolclass=pool.NullPool
    )
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"version_table_schema": "forms"})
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

    app = FastAPI(title="GetAudits forms migrations", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events")
    def migrate(event: dict[str, Any] | None = Body(default=None)) -> Any:  # noqa: B008 FastAPI
        if event and event.get("op") == "support":
            return _support(url, event)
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


def _support(url: str, event: dict[str, Any]) -> Any:
    """008 T3 (plan A6): one support command on the owner connection; never migrates."""
    from getaudits_shared.mail import transport_from_env

    from getaudits_forms import support

    try:
        result = support.run(url, event, transport_from_env())
    except support.SupportError as exc:
        return JSONResponse(status_code=400, content={"status": "refused", "error": str(exc)})
    except Exception:
        log.exception("support command failed")
        return JSONResponse(
            status_code=500,
            content={"status": "failed", "error": "support command failed; see the function log"},
        )
    return {"status": "ok", "result": result}


app = create_migrate_app()
