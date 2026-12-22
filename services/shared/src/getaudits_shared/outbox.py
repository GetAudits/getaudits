"""Transactional outbox and inbox tables (005 plan A2, A4; ADR-002 rule 2).

`enqueue` writes an event inside the caller's tenant transaction, so the event exists exactly when
the change that caused it was committed. Row-level security keeps the service's app role inside
one tenant; the relay needs every tenant's pending rows, so each schema gets a no-login role
`<schema>_relay` that owns two security definer functions, `outbox_pending(limit)` and
`outbox_mark_sent(ids)`. The app role may only execute them; it never bypasses row security
(the 004 `tenants_to_extend` pattern).

`upgrade_sql` and `downgrade_sql` give the statements a service's migration runs, in order, as a
user that is a member of the schema's owner role.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from getaudits_shared.roles import harden_role

_NAME = re.compile(r"^[a-z][a-z_]{0,40}$")
SETTING = "current_setting('app.tenant_id', true)"


def _names(schema: str, owner: str, app: str) -> tuple[str, str, str, str]:
    for name in (schema, owner, app):
        if not _NAME.fullmatch(name):
            raise ValueError(f"not a valid name: {name!r}")
    return schema, owner, app, f"{schema}_relay"


async def enqueue(
    cur: AsyncCursor,
    schema: str,
    kind: str,
    data: dict[str, Any],
    *,
    producer: str,
    at: datetime | None = None,
) -> str:
    """Add an event for the current tenant (set by the caller's transaction); returns its id."""
    _names(schema, "x", "x")
    await cur.execute("SELECT current_setting('app.tenant_id', true) AS tenant")
    tenant = (await cur.fetchone())["tenant"]
    event = Event(
        id=new_id(),
        kind=kind,
        tenant_id=tenant,
        at=at or datetime.now(UTC),
        producer=producer,
        data=data,
    )
    await cur.execute(
        f"INSERT INTO {schema}.outbox (id, tenant_id, kind, data, created_at)"
        " VALUES (%s, %s, %s, %s, %s)",
        (event.id, event.tenant_id, event.kind, Jsonb(event.model_dump(mode="json")), event.at),
    )
    return event.id


async def pending(cur: AsyncCursor, schema: str, limit: int) -> list[Event]:
    """Unsent events of every tenant, oldest first (through the relay function)."""
    _names(schema, "x", "x")
    await cur.execute(f"SELECT data FROM {schema}.outbox_pending(%s)", (limit,))
    return [Event.model_validate(row["data"]) for row in await cur.fetchall()]


async def mark_sent(cur: AsyncCursor, schema: str, ids: list[str]) -> int:
    _names(schema, "x", "x")
    await cur.execute(f"SELECT {schema}.outbox_mark_sent(%s) AS n", (ids,))
    return (await cur.fetchone())["n"]


def upgrade_sql(schema: str, owner: str, app: str) -> list[str]:
    schema, owner, app, relay = _names(schema, owner, app)
    tenant_policy = f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    return [
        f"""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{relay}') THEN
            CREATE ROLE {relay} NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
          END IF;
        END $$
        """,
        harden_role(relay, login=False),
        f"""
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, '{relay}', 'MEMBER') THEN
            EXECUTE format('GRANT {relay} TO %I', current_user);
          END IF;
        END $$
        """,
        f"GRANT USAGE ON SCHEMA {schema} TO {relay}",
        f"SET LOCAL ROLE {owner}",
        f"""
        CREATE TABLE {schema}.outbox (
          id char(32) PRIMARY KEY CHECK (id ~ '^[0-9a-f]{{32}}$'),
          tenant_id char(32) NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{{32}}$'),
          kind text NOT NULL,
          data jsonb NOT NULL,
          created_at timestamptz NOT NULL,
          sent_at timestamptz
        )
        """,
        f"CREATE INDEX outbox_unsent ON {schema}.outbox (created_at, id) WHERE sent_at IS NULL",
        f"""
        CREATE TABLE {schema}.inbox (
          tenant_id char(32) NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{{32}}$'),
          event_id char(32) NOT NULL CHECK (event_id ~ '^[0-9a-f]{{32}}$'),
          kind text NOT NULL,
          received_at timestamptz NOT NULL,
          PRIMARY KEY (tenant_id, event_id)
        )
        """,
        f"ALTER TABLE {schema}.outbox ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {schema}.outbox FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY tenant_isolation ON {schema}.outbox TO {app} {tenant_policy}",
        f"ALTER TABLE {schema}.inbox ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {schema}.inbox FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY tenant_isolation ON {schema}.inbox TO {app} {tenant_policy}",
        f"GRANT SELECT, INSERT ON {schema}.outbox TO {app}",
        f"GRANT SELECT, INSERT ON {schema}.inbox TO {app}",
        f"GRANT SELECT, UPDATE (sent_at) ON {schema}.outbox TO {relay}",
        f"CREATE POLICY relay_reads ON {schema}.outbox FOR SELECT TO {relay} USING (true)",
        f"CREATE POLICY relay_marks ON {schema}.outbox FOR UPDATE TO {relay}"
        " USING (true) WITH CHECK (true)",
        f"""
        CREATE FUNCTION {schema}.outbox_pending(p_limit integer)
          RETURNS TABLE (data jsonb)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT o.data FROM {schema}.outbox o
          WHERE o.sent_at IS NULL
          ORDER BY o.created_at, o.id
          LIMIT least(greatest(p_limit, 1), 500)
        $$
        """,
        f"""
        CREATE FUNCTION {schema}.outbox_mark_sent(p_ids char(32)[])
          RETURNS integer
          LANGUAGE sql VOLATILE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          WITH done AS (
            UPDATE {schema}.outbox SET sent_at = clock_timestamp()
            WHERE id = ANY (p_ids) AND sent_at IS NULL
            RETURNING 1
          )
          SELECT count(*)::integer FROM done
        $$
        """,
        f"REVOKE ALL ON FUNCTION {schema}.outbox_pending(integer) FROM PUBLIC",
        f"REVOKE ALL ON FUNCTION {schema}.outbox_mark_sent(char(32)[]) FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION {schema}.outbox_pending(integer) TO {app}",
        f"GRANT EXECUTE ON FUNCTION {schema}.outbox_mark_sent(char(32)[]) TO {app}",
        "RESET ROLE",
        # A new owner needs CREATE on the schema only for the moment of the change.
        f"GRANT CREATE ON SCHEMA {schema} TO {relay}",
        f"ALTER FUNCTION {schema}.outbox_pending(integer) OWNER TO {relay}",
        f"ALTER FUNCTION {schema}.outbox_mark_sent(char(32)[]) OWNER TO {relay}",
        f"REVOKE CREATE ON SCHEMA {schema} FROM {relay}",
    ]


def downgrade_sql(schema: str, owner: str, app: str) -> list[str]:
    schema, owner, app, relay = _names(schema, owner, app)
    return [
        f"ALTER FUNCTION {schema}.outbox_pending(integer) OWNER TO {owner}",
        f"ALTER FUNCTION {schema}.outbox_mark_sent(char(32)[]) OWNER TO {owner}",
        f"SET LOCAL ROLE {owner}",
        f"DROP FUNCTION {schema}.outbox_pending(integer)",
        f"DROP FUNCTION {schema}.outbox_mark_sent(char(32)[])",
        f"DROP TABLE {schema}.inbox",
        f"DROP TABLE {schema}.outbox",
        "RESET ROLE",
        f"REVOKE USAGE ON SCHEMA {schema} FROM {relay}",
    ]
