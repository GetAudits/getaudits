"""Audits schema: roles, checklist copies, audits, attachments, report numbers, activity log,
outbox and inbox (feature 005 T5; plan data model, A2, A4, A11, A13).

Checklists come from the forms service as `checklist.changed` events (plan A6): `checklists`
keeps each checklist's latest state and `checklist_versions` every published version's content,
so an audit always answers the version it started on. Companies, locations and users live in the
platform service, so their ids here are checked 32-character ids without a database link and
their names are copied at start (ADR-002). Every table forces row-level security on
`app.tenant_id`. Nothing is ever deleted (constitution Article 4): `audits_app` may only select,
insert and update.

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
TABLES = [
    "checklists",
    "checklist_versions",
    "audits",
    "attachments",
    "report_counters",
    "activity_log",
]
GRANTS = {
    "checklists": "SELECT, INSERT, UPDATE",
    "checklist_versions": "SELECT, INSERT",
    "audits": "SELECT, INSERT, UPDATE",
    "attachments": "SELECT, INSERT, UPDATE",
    "report_counters": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'audits_owner') THEN
            CREATE ROLE audits_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'audits_app') THEN
            CREATE ROLE audits_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE audits_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE audits_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'audits_owner', 'MEMBER') THEN
            EXECUTE format('GRANT audits_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA audits TO audits_owner")
    op.execute("REVOKE ALL ON SCHEMA audits FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA audits TO audits_app")
    op.execute("SET LOCAL ROLE audits_owner")

    # The latest state of each published checklist (plan A6).
    op.execute(
        "CREATE TABLE audits.checklists ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        " name text NOT NULL,"
        " department_ids text[] NOT NULL DEFAULT '{}',"
        " tag_ids text[] NOT NULL DEFAULT '{}',"
        " status text NOT NULL CHECK (status IN ('active', 'archived')),"
        " in_use boolean NOT NULL DEFAULT true,"
        f" version_id {_id('version_id')},"
        " event_at timestamptz NOT NULL,"
        " received_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE TABLE audits.checklist_versions ("
        f" tenant_id {_id('tenant_id')},"
        f" version_id {_id('version_id')},"
        f" checklist_id {_id('checklist_id')},"
        " checklist_name text NOT NULL,"
        " number integer NOT NULL CHECK (number >= 1),"
        " content jsonb NOT NULL,"
        " max_score numeric NOT NULL DEFAULT 0,"
        " published_at timestamptz NOT NULL,"
        " received_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, version_id))"
    )

    op.execute(
        "CREATE TABLE audits.audits ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " report_no text NOT NULL CHECK (report_no ~ '^AUD-[0-9]{6,}$'),"
        f" company_id {_id('company_id')},"
        " company_name text NOT NULL,"
        f" location_id {_id('location_id')},"
        " location_code text NOT NULL DEFAULT '',"
        " location_name text NOT NULL,"
        " time_zone text NOT NULL,"
        f" checklist_id {_id('checklist_id')},"
        " checklist_name text NOT NULL,"
        " department_ids text[] NOT NULL DEFAULT '{}',"
        " tag_ids text[] NOT NULL DEFAULT '{}',"
        f" version_id {_id('version_id')},"
        " version_number integer NOT NULL,"
        f" occurrence_id {_opt('occurrence_id')},"
        f" auditor_id {_id('auditor_id')},"
        " auditor_name text NOT NULL,"
        " audit_date date NOT NULL,"
        # 1 in progress, 2 submitted (plan A13).
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " answers jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(answers) = 'object'),"
        " setup jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(setup) = 'array'),"
        " score numeric NOT NULL DEFAULT 0,"
        " max_score numeric NOT NULL DEFAULT 0,"
        " percentage numeric CHECK (percentage BETWEEN 0 AND 100),"
        " failed_count integer NOT NULL DEFAULT 0 CHECK (failed_count >= 0),"
        " revision integer NOT NULL DEFAULT 0 CHECK (revision >= 0),"
        " started_at timestamptz NOT NULL,"
        f" started_by {_id('started_by')},"
        " submitted_at timestamptz,"
        f" submitted_by {_opt('submitted_by')},"
        " submitted_by_name text,"
        " reopened_count integer NOT NULL DEFAULT 0 CHECK (reopened_count >= 0),"
        " archived boolean NOT NULL DEFAULT false,"
        " archive_reason text CHECK (length(archive_reason) <= 500),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " CHECK (status = 1 OR submitted_at IS NOT NULL),"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, version_id)"
        " REFERENCES audits.checklist_versions (tenant_id, version_id))"
    )
    op.execute("CREATE UNIQUE INDEX audits_report_no ON audits.audits (tenant_id, report_no)")
    op.execute("CREATE INDEX audits_updated ON audits.audits (tenant_id, updated_at DESC)")
    op.execute("CREATE INDEX audits_auditor ON audits.audits (tenant_id, auditor_id)")
    op.execute("CREATE INDEX audits_location ON audits.audits (tenant_id, location_id)")
    op.execute(
        "CREATE INDEX audits_occurrence ON audits.audits (tenant_id, occurrence_id)"
        " WHERE occurrence_id IS NOT NULL"
    )

    op.execute(
        "CREATE TABLE audits.attachments ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " audit_id char(32) NOT NULL,"
        " question_id text NOT NULL CHECK (length(question_id) BETWEEN 1 AND 64),"
        " kind text NOT NULL CHECK (kind IN ('photo', 'file')),"
        " content_type text NOT NULL CHECK (length(content_type) <= 100),"
        " size integer NOT NULL CHECK (size BETWEEN 1 AND 10485760),"
        " file_name text NOT NULL CHECK (btrim(file_name) <> '' AND length(file_name) <= 255),"
        " storage_key text NOT NULL,"
        " state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'stored', 'removed')),"
        f" added_by {_id('added_by')},"
        " added_at timestamptz NOT NULL DEFAULT now(),"
        f" removed_by {_opt('removed_by')},"
        " removed_at timestamptz,"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, audit_id) REFERENCES audits.audits (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX attachments_audit ON audits.attachments (tenant_id, audit_id, question_id)"
    )

    # Report numbers per tenant (plan A11).
    op.execute(
        "CREATE TABLE audits.report_counters ("
        f" tenant_id {_id('tenant_id')} PRIMARY KEY,"
        " next bigint NOT NULL DEFAULT 1 CHECK (next >= 1))"
    )

    op.execute(
        "CREATE TABLE audits.activity_log ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_opt('user_id')},"
        " user_name text,"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON audits.activity_log (tenant_id, entity_type, entity_id)"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE audits.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE audits.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON audits.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON audits.{table} TO audits_app")
    op.execute("RESET ROLE")
    # Events out (audit.started, audit.submitted, audit.reopened) and in (plan A2, A4).
    for statement in outbox.upgrade_sql("audits", "audits_owner", "audits_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("audits", "audits_owner", "audits_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE audits_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE audits.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA audits FROM audits_app, audits_owner")
