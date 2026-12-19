"""Reports schema: roles, copies of submitted audits and of actions, reports, settings, logos,
outbox and inbox (feature 006 T18; plan A14).

Audits, actions, companies, locations and checklists live in other services, so their ids here
are checked 32-character ids without a database link (ADR-002). Every table forces row-level
security on `app.tenant_id`. Nothing is ever deleted (constitution Article 4): `reports_app` may
only select, insert and update; a reopened or archived audit's copy is withdrawn (BR-006-05).

Revision ID: 0001
Revises:
"""

from alembic import op
from getaudits_shared import outbox

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["audit_results", "reports", "action_facts", "settings", "logos"]
GRANTS = {
    "audit_results": "SELECT, INSERT, UPDATE",
    "reports": "SELECT, INSERT, UPDATE",
    "action_facts": "SELECT, INSERT, UPDATE",
    "settings": "SELECT, INSERT, UPDATE",
    "logos": "SELECT, INSERT, UPDATE",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def _obj(col: str) -> str:
    return f"jsonb NOT NULL DEFAULT '{{}}' CHECK (jsonb_typeof({col}) = 'object')"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'reports_owner') THEN
            CREATE ROLE reports_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'reports_app') THEN
            CREATE ROLE reports_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE reports_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE reports_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'reports_owner', 'MEMBER') THEN
            EXECUTE format('GRANT reports_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA reports TO reports_owner")
    op.execute("REVOKE ALL ON SCHEMA reports FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA reports TO reports_app")
    op.execute("SET LOCAL ROLE reports_owner")

    # One copy per submitted audit (plan A2, A14): the columns summaries filter and group by,
    # the rest of the event in `data`. `changed_at` is the time of the last applied event, so a
    # late older event never undoes a newer one.
    op.execute(
        "CREATE TABLE reports.audit_results ("
        f" tenant_id {_id('tenant_id')},"
        f" audit_id {_id('audit_id')},"
        f" checklist_id {_id('checklist_id')},"
        f" company_id {_id('company_id')},"
        f" location_id {_id('location_id')},"
        " department_ids text[] NOT NULL DEFAULT '{}',"
        f" auditor_id {_opt('auditor_id')},"
        " report_no text NOT NULL CHECK (btrim(report_no) <> '' AND length(report_no) <= 32),"
        " audit_date date NOT NULL,"
        " submitted_at timestamptz NOT NULL,"
        " percentage numeric(6, 2) CHECK (percentage BETWEEN 0 AND 100),"
        " rating text CHECK (length(rating) <= 32),"
        " failed_count integer NOT NULL DEFAULT 0 CHECK (failed_count >= 0),"
        f" data {_obj('data')},"
        # BR-006-05: a reopened audit's copy is withdrawn until it is submitted again; an
        # archived one until it is restored.
        " reopened boolean NOT NULL DEFAULT false,"
        " archived boolean NOT NULL DEFAULT false,"
        " withdrawn boolean GENERATED ALWAYS AS (reopened OR archived) STORED,"
        " changed_at timestamptz NOT NULL,"
        " received_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, audit_id))"
    )
    op.execute(
        "CREATE INDEX audit_results_history ON reports.audit_results"
        " (tenant_id, checklist_id, location_id, submitted_at DESC)"
    )
    op.execute("CREATE INDEX audit_results_date ON reports.audit_results (tenant_id, audit_date)")

    # Each PDF made for an audit (plan A16): a new version per submission or settings change.
    op.execute(
        "CREATE TABLE reports.reports ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" audit_id {_id('audit_id')},"
        " version integer NOT NULL CHECK (version >= 1),"
        " settings_version integer NOT NULL CHECK (settings_version >= 1),"
        " storage_key text NOT NULL CHECK (btrim(storage_key) <> ''"
        " AND length(storage_key) <= 512),"
        " made_at timestamptz NOT NULL,"
        " withdrawn boolean NOT NULL DEFAULT false,"
        " PRIMARY KEY (tenant_id, id),"
        " UNIQUE (tenant_id, audit_id, version),"
        " FOREIGN KEY (tenant_id, audit_id) REFERENCES reports.audit_results (tenant_id, audit_id))"
    )

    # The latest state of each action, from `action.changed` (plan A14).
    op.execute(
        "CREATE TABLE reports.action_facts ("
        f" tenant_id {_id('tenant_id')},"
        f" action_id {_id('action_id')},"
        " number text NOT NULL CHECK (length(number) <= 32),"
        " status text NOT NULL CHECK (length(status) <= 32),"
        " archived boolean NOT NULL DEFAULT false,"
        " priority text CHECK (length(priority) <= 100),"
        " due_at timestamptz,"
        f" company_id {_opt('company_id')},"
        f" location_id {_opt('location_id')},"
        f" checklist_id {_opt('checklist_id')},"
        f" audit_id {_opt('audit_id')},"
        " closed_at timestamptz,"
        f" data {_obj('data')},"
        " changed_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, action_id))"
    )
    op.execute("CREATE INDEX action_facts_due ON reports.action_facts (tenant_id, due_at)")
    op.execute(
        "CREATE INDEX action_facts_audit ON reports.action_facts (tenant_id, audit_id)"
        " WHERE audit_id IS NOT NULL"
    )

    # Report settings: one tenant-level row (no checklist) and at most one per checklist.
    op.execute(
        "CREATE TABLE reports.settings ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" checklist_id {_opt('checklist_id')},"
        " version integer NOT NULL DEFAULT 1 CHECK (version >= 1),"
        f" payload {_obj('payload')},"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX settings_tenant ON reports.settings (tenant_id)"
        " WHERE checklist_id IS NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX settings_checklist ON reports.settings (tenant_id, checklist_id)"
        " WHERE checklist_id IS NOT NULL"
    )

    # Uploaded report logos (PNG or JPEG up to 1 MB, plan A16).
    op.execute(
        "CREATE TABLE reports.logos ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        " storage_key text NOT NULL CHECK (btrim(storage_key) <> ''"
        " AND length(storage_key) <= 512),"
        " content_type text NOT NULL CHECK (content_type IN ('image/png', 'image/jpeg')),"
        " size_bytes integer NOT NULL CHECK (size_bytes BETWEEN 1 AND 1048576),"
        " archived boolean NOT NULL DEFAULT false,"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE reports.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE reports.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON reports.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON reports.{table} TO reports_app")
    op.execute("RESET ROLE")
    # Events out (report.ready, T20) and in (audit.*, action.changed).
    for statement in outbox.upgrade_sql("reports", "reports_owner", "reports_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("reports", "reports_owner", "reports_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE reports_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE reports.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA reports FROM reports_app, reports_owner")
