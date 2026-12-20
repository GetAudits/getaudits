"""Alembic environment. The version table lives in the notifications schema."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

SCHEMA = "notifications"


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url") or os.environ.get(
        "GETAUDITS_MIGRATION_DATABASE_URL", ""
    )
    if not url:
        raise RuntimeError("set GETAUDITS_MIGRATION_DATABASE_URL or sqlalchemy.url")
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=None,
            version_table_schema=SCHEMA,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("offline migrations are not supported")
run_migrations_online()
