"""Joining schema: roles, invitations, settings, the activity log and the public request limit
(feature 033 T2; FR-033-01 to 07, 09, 14, 18).

Users, roles, locations and companies live in the platform, so their ids here are checked
32-character ids without a database link (ADR-002), and the names an invitation shows are kept
with it. Every tenant table forces row-level security on `app.tenant_id`. Nothing is ever deleted
(constitution Article 4), and the activity log is append only.

`secret_hash` is a keyed hash of the secret in the link, so a copy of the database holds nothing
that can be used to join (AC-033-12). An expired invitation is a waiting one past `ends_at`.

`public_tries` belongs to no tenant: someone who opens a link is not known yet. It holds a keyed
hash of an address and a count. `joining_app` has no rights on it and reaches it through one
function that adds one try and returns the count.

Revision ID: 0001
Revises:
"""

from alembic import op
from getaudits_shared import outbox, trail
from getaudits_shared.roles import harden_role

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

HEX = "~ '^[0-9a-f]{32}$'"
SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["invitations", "settings", "activity_log"]
GRANTS = {
    "invitations": "SELECT, INSERT, UPDATE",
    "settings": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
}
TRIES = "joining.public_tries_add(text, integer)"
REMIND = "joining.tenants_to_remind(timestamptz)"


def _role(name: str, *, login: bool = True) -> None:
    kind = "LOGIN" if login else "NOLOGIN"
    op.execute(
        f"""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{name}') THEN
            CREATE ROLE {name} {kind} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
          END IF;
        END $$
        """  # noqa: S608  (fixed names, no input)
    )
    op.execute(harden_role(name, login=login))


def _member(name: str) -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, '{name}', 'MEMBER') THEN
            EXECUTE format('GRANT {name} TO %I', current_user);
          END IF;
        END $$
        """
    )


def upgrade() -> None:
    _role("joining_owner")
    _role("joining_app")
    _role("joining_job", login=False)
    _member("joining_owner")
    _member("joining_job")
    op.execute("GRANT USAGE, CREATE ON SCHEMA joining TO joining_owner")
    op.execute("REVOKE ALL ON SCHEMA joining FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA joining TO joining_app, joining_job")
    op.execute("SET LOCAL ROLE joining_owner")

    op.execute(
        f"""CREATE TABLE joining.invitations (
          tenant_id char(32) NOT NULL CHECK (tenant_id {HEX}),
          id char(32) NOT NULL CHECK (id {HEX}),
          kind text NOT NULL CHECK (kind IN ('person', 'company', 'staff')),
          email text NOT NULL CHECK (email = lower(btrim(email)) AND length(email) <= 254),
          first_name text NOT NULL DEFAULT '' CHECK (length(first_name) <= 60),
          last_name text NOT NULL DEFAULT '' CHECK (length(last_name) <= 60),
          details jsonb NOT NULL CHECK (jsonb_typeof(details) = 'object'),
          company_name text NOT NULL CHECK (length(company_name) <= 200),
          message text NOT NULL DEFAULT '' CHECK (length(message) <= 500),
          invited_by char(32) NOT NULL CHECK (invited_by {HEX}),
          invited_by_name text NOT NULL CHECK (length(invited_by_name) <= 200),
          invited_by_email text CHECK (length(invited_by_email) <= 254),
          state text NOT NULL CHECK (state IN ('to_confirm', 'waiting', 'accepted', 'withdrawn')),
          confirmed_by char(32) CHECK (confirmed_by {HEX}),
          secret_hash char(64) CHECK (secret_hash ~ '^[0-9a-f]{{64}}$'),
          used_hash char(64) CHECK (used_hash ~ '^[0-9a-f]{{64}}$'),
          new_tenant_id char(32) CHECK (new_tenant_id {HEX}),
          created_at timestamptz NOT NULL,
          updated_at timestamptz NOT NULL,
          ends_at timestamptz NOT NULL,
          sent_at timestamptz,
          opened_at timestamptz,
          reminded_at timestamptz,
          accepted_at timestamptz,
          PRIMARY KEY (tenant_id, id),
          CHECK ((kind = 'company') = (new_tenant_id IS NOT NULL)),
          CHECK ((state = 'waiting') = (secret_hash IS NOT NULL)),
          CHECK ((state = 'accepted') = (accepted_at IS NOT NULL)),
          CHECK (confirmed_by IS NULL OR confirmed_by <> invited_by))"""
    )
    op.execute(
        "CREATE UNIQUE INDEX invitations_one_open ON joining.invitations (tenant_id, kind, email)"
        " WHERE state IN ('to_confirm', 'waiting')"
    )
    op.execute(
        "CREATE UNIQUE INDEX invitations_secret ON joining.invitations (tenant_id, secret_hash)"
        " WHERE secret_hash IS NOT NULL"
    )
    # The link that was used, or the last one of a withdrawn invitation, still says why it is over.
    op.execute(
        "CREATE INDEX invitations_used ON joining.invitations (tenant_id, used_hash)"
        " WHERE used_hash IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX invitations_list ON joining.invitations (tenant_id, kind, created_at, id)"
    )
    op.execute(
        "CREATE INDEX invitations_to_remind ON joining.invitations (ends_at)"
        " WHERE state = 'waiting' AND reminded_at IS NULL"
    )

    op.execute(
        f"""CREATE TABLE joining.settings (
          tenant_id char(32) PRIMARY KEY CHECK (tenant_id {HEX}),
          days smallint NOT NULL DEFAULT 7 CHECK (days IN (3, 7, 14, 30)),
          remind boolean NOT NULL DEFAULT true,
          domains text[] NOT NULL DEFAULT '{{}}' CHECK (cardinality(domains) <= 50),
          message text NOT NULL DEFAULT '' CHECK (length(message) <= 500),
          updated_at timestamptz NOT NULL)"""
    )

    op.execute(
        f"""CREATE TABLE joining.activity_log (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL CHECK (tenant_id {HEX}),
          user_id char(32) CHECK (user_id {HEX}),
          user_name text,
          at timestamptz NOT NULL DEFAULT now(),
          action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,
          before jsonb, after jsonb, request_id text)"""
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON joining.activity_log (tenant_id, entity_type, entity_id)"
    )
    op.execute("CREATE INDEX activity_log_by_time ON joining.activity_log (tenant_id, action, at)")

    for table in TABLES:
        op.execute(f"ALTER TABLE joining.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE joining.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON joining.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON joining.{table} TO joining_app")

    op.execute(
        "CREATE TABLE joining.public_tries ("
        " address_hash char(64) PRIMARY KEY CHECK (address_hash ~ '^[0-9a-f]{64}$'),"
        " since timestamptz NOT NULL,"
        " tries integer NOT NULL CHECK (tries >= 0))"
    )
    op.execute("ALTER TABLE joining.public_tries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE joining.public_tries FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY owner_counts ON joining.public_tries TO joining_owner"
        " USING (true) WITH CHECK (true)"
    )
    op.execute(
        """
        CREATE FUNCTION joining.public_tries_add(p_address_hash text, p_window_seconds integer)
          RETURNS integer
          LANGUAGE sql VOLATILE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          INSERT INTO joining.public_tries AS t (address_hash, since, tries)
          VALUES (p_address_hash, now(), 1)
          ON CONFLICT (address_hash) DO UPDATE SET
            tries = CASE WHEN t.since > now() - make_interval(secs => p_window_seconds)
                         THEN t.tries + 1 ELSE 1 END,
            since = CASE WHEN t.since > now() - make_interval(secs => p_window_seconds)
                         THEN t.since ELSE now() END
          RETURNING tries
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {TRIES} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {TRIES} TO joining_app")

    # The daily job's tenant list: only these columns, every tenant, read only.
    op.execute(
        "GRANT SELECT (tenant_id, state, sent_at, ends_at, reminded_at)"
        " ON joining.invitations TO joining_job"
    )
    op.execute(
        "CREATE POLICY remind_job_lists_tenants ON joining.invitations"
        " FOR SELECT TO joining_job USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION joining.tenants_to_remind(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT i.tenant_id FROM joining.invitations i
          WHERE i.state = 'waiting' AND i.sent_at IS NOT NULL AND i.reminded_at IS NULL
            AND i.ends_at > p_now AND i.ends_at <= p_now + interval '2 days'
          ORDER BY 1
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {REMIND} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {REMIND} TO joining_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA joining TO joining_job")
    op.execute(f"ALTER FUNCTION {REMIND} OWNER TO joining_job")
    op.execute("REVOKE CREATE ON SCHEMA joining FROM joining_job")
    # Every logged change goes to the platform's audit trail through the outbox (009 plan A11).
    for statement in outbox.upgrade_sql("joining", "joining_owner", "joining_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE joining_owner")
    for statement in trail.source_upgrade_sql("joining"):
        op.execute(statement)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE joining_owner")
    for statement in trail.source_downgrade_sql("joining"):
        op.execute(statement)
    op.execute("RESET ROLE")
    for statement in outbox.downgrade_sql("joining", "joining_owner", "joining_app"):
        op.execute(statement)
    op.execute(f"ALTER FUNCTION {REMIND} OWNER TO joining_owner")
    op.execute("SET LOCAL ROLE joining_owner")
    op.execute(f"DROP FUNCTION {REMIND}")
    op.execute(f"DROP FUNCTION {TRIES}")
    op.execute("DROP TABLE joining.public_tries")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE joining.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA joining FROM joining_app, joining_owner, joining_job")
