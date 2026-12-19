"""Actions schema: roles, configurations, assignee rules, actions and their assignees, evidence
and extensions, numbers, activity log, third-party codes and sessions, audit result copies,
saved views, outbox and inbox (feature 006 T5; plan A5, A6, A7, A12).

Companies, locations, users, checklists and audits live in other services, so their ids here are
checked 32-character ids without a database link and their names are copied when an action is
raised (ADR-002). Every table forces row-level security on `app.tenant_id`, the third-party
tables included: the emailed link carries the tenant id, so every third-party lookup runs inside
the tenant like any other request (tasks.md log, T5). Nothing is ever deleted (constitution
Article 4): `actions_app` may only select, insert and update.

Revision ID: 0001
Revises:
"""

from alembic import op
from getaudits_shared import outbox, saved_views

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
EMAIL = "text CHECK ({col} ~ '^[^@\\s]+@[^@\\s]+$' AND length({col}) <= 254)"
TABLES = [
    "configurations",
    "configuration_versions",
    "assignee_rules",
    "counters",
    "actions",
    "action_assignees",
    "evidence",
    "extensions",
    "activity_log",
    "third_party_codes",
    "third_party_sessions",
    "audit_results",
]
GRANTS = {
    "configurations": "SELECT, INSERT, UPDATE",
    "configuration_versions": "SELECT, INSERT",
    "assignee_rules": "SELECT, INSERT, UPDATE",
    "counters": "SELECT, INSERT, UPDATE",
    "actions": "SELECT, INSERT, UPDATE",
    "action_assignees": "SELECT, INSERT, UPDATE",
    "evidence": "SELECT, INSERT, UPDATE",
    "extensions": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
    "third_party_codes": "SELECT, INSERT, UPDATE",
    "third_party_sessions": "SELECT, INSERT, UPDATE",
    "audit_results": "SELECT, INSERT, UPDATE",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def _email(col: str) -> str:
    return EMAIL.format(col=col)


def _text(col: str, limit: int) -> str:
    return f"text NOT NULL CHECK (btrim({col}) <> '' AND length({col}) <= {limit})"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'actions_owner') THEN
            CREATE ROLE actions_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'actions_app') THEN
            CREATE ROLE actions_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE actions_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE actions_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'actions_owner', 'MEMBER') THEN
            EXECUTE format('GRANT actions_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA actions TO actions_owner")
    op.execute("REVOKE ALL ON SCHEMA actions FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA actions TO actions_app")
    op.execute("SET LOCAL ROLE actions_owner")

    # Action settings (FR-006-23): every save makes a new version; actions keep the version they
    # were raised on (plan A5).
    op.execute(
        "CREATE TABLE actions.configurations ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" name {_text('name', 100)},"
        f" action_type {_text('action_type', 100)},"
        " description text NOT NULL DEFAULT '' CHECK (length(description) <= 1000),"
        " apply_mode text NOT NULL CHECK (apply_mode IN ('manual', 'on_failure')),"
        " is_default boolean NOT NULL DEFAULT false,"
        " version integer NOT NULL DEFAULT 1 CHECK (version >= 1),"
        " payload jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(payload) = 'object'),"
        " scope_checklist_ids text[] NOT NULL DEFAULT '{}',"
        " scope_department_ids text[] NOT NULL DEFAULT '{}',"
        # 1 active, 2 archived.
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX configurations_one_default ON actions.configurations (tenant_id)"
        " WHERE is_default AND status = 1"
    )
    op.execute(
        "CREATE TABLE actions.configuration_versions ("
        f" tenant_id {_id('tenant_id')},"
        f" configuration_id {_id('configuration_id')},"
        " version integer NOT NULL CHECK (version >= 1),"
        " name text NOT NULL,"
        " payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, configuration_id, version),"
        " FOREIGN KEY (tenant_id, configuration_id)"
        " REFERENCES actions.configurations (tenant_id, id))"
    )

    op.execute(
        "CREATE TABLE actions.assignee_rules ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" name {_text('name', 100)},"
        " rule_type text NOT NULL"
        " CHECK (rule_type IN ('location', 'checklist', 'checklist_location', 'ad_hoc')),"
        " location_ids text[] NOT NULL DEFAULT '{}',"
        " checklist_ids text[] NOT NULL DEFAULT '{}',"
        " assignees jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(assignees) = 'array'),"
        " is_default boolean NOT NULL DEFAULT false,"
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )

    # Action numbers per tenant (ACT-000001).
    op.execute(
        "CREATE TABLE actions.counters ("
        f" tenant_id {_id('tenant_id')} PRIMARY KEY,"
        " next bigint NOT NULL DEFAULT 1 CHECK (next >= 1))"
    )

    op.execute(
        "CREATE TABLE actions.actions ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " number text NOT NULL CHECK (number ~ '^ACT-[0-9]{6,}$'),"
        f" configuration_id {_id('configuration_id')},"
        " configuration_version integer NOT NULL CHECK (configuration_version >= 1),"
        f" action_type {_text('action_type', 100)},"
        f" title {_text('title', 200)},"
        " description text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),"
        " source text NOT NULL CHECK (source IN ('audit', 'ad_hoc', 'automatic')),"
        " priority_key text CHECK (length(priority_key) <= 64),"
        " priority_label text CHECK (length(priority_label) <= 100),"
        " priority_colour text CHECK (priority_colour ~ '^#[0-9a-fA-F]{6}$'),"
        " due_at timestamptz NOT NULL,"
        " time_zone text NOT NULL,"
        f" company_id {_id('company_id')},"
        " company_name text NOT NULL,"
        f" location_id {_id('location_id')},"
        " location_name text NOT NULL,"
        f" checklist_id {_opt('checklist_id')},"
        " checklist_name text,"
        f" version_id {_opt('version_id')},"
        " department_ids text[] NOT NULL DEFAULT '{}',"
        f" audit_id {_opt('audit_id')},"
        " report_no text,"
        " audit_date date,"
        " question_id text CHECK (length(question_id) BETWEEN 1 AND 64),"
        " question_text text,"
        # 1 open, 2 in progress, 3 submitted, 4 rejected, 5 closed (plan A7).
        " status smallint NOT NULL DEFAULT 1 CHECK (status BETWEEN 1 AND 5),"
        " archived boolean NOT NULL DEFAULT false,"
        " archive_reason text CHECK (length(archive_reason) <= 500),"
        f" repeat_of {_opt('repeat_of')},"
        f" raised_by {_opt('raised_by')},"
        " raised_by_name text NOT NULL,"
        " raised_at timestamptz NOT NULL,"
        " started_at timestamptz,"
        " submitted_at timestamptz,"
        " closed_at timestamptz,"
        f" closed_by {_opt('closed_by')},"
        " closed_by_name text,"
        " rejected_reason text CHECK (length(rejected_reason) <= 1000),"
        " resolution jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(resolution) = 'object'),"
        " custom_fields jsonb NOT NULL DEFAULT '{}'"
        " CHECK (jsonb_typeof(custom_fields) = 'object'),"
        " reopened_count integer NOT NULL DEFAULT 0 CHECK (reopened_count >= 0),"
        # The due date the last reminder was sent for, so a moved date gets its own reminder.
        " due_soon_sent_for timestamptz,"
        " overdue_sent_for timestamptz,"
        " revision integer NOT NULL DEFAULT 0 CHECK (revision >= 0),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " CHECK (status <> 5 OR closed_at IS NOT NULL),"
        " CHECK (source <> 'audit' OR audit_id IS NOT NULL),"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, configuration_id, configuration_version)"
        " REFERENCES actions.configuration_versions (tenant_id, configuration_id, version))"
    )
    op.execute("CREATE UNIQUE INDEX actions_number ON actions.actions (tenant_id, number)")
    op.execute("CREATE INDEX actions_updated ON actions.actions (tenant_id, updated_at DESC)")
    op.execute("CREATE INDEX actions_due ON actions.actions (tenant_id, due_at) WHERE status < 5")
    op.execute("CREATE INDEX actions_location ON actions.actions (tenant_id, location_id)")
    op.execute("CREATE INDEX actions_raised_by ON actions.actions (tenant_id, raised_by)")
    op.execute(
        "CREATE INDEX actions_audit ON actions.actions (tenant_id, audit_id)"
        " WHERE audit_id IS NOT NULL"
    )

    # A person in GetAudits or, for a third party, an email address; never both (plan A12).
    op.execute(
        "CREATE TABLE actions.action_assignees ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " action_id char(32) NOT NULL,"
        f" user_id {_opt('user_id')},"
        f" email {_email('email')},"
        " name text NOT NULL,"
        " added_at timestamptz NOT NULL DEFAULT now(),"
        " removed_at timestamptz,"
        " CHECK ((user_id IS NULL) <> (email IS NULL)),"
        " FOREIGN KEY (tenant_id, action_id) REFERENCES actions.actions (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX action_assignees_user ON actions.action_assignees"
        " (tenant_id, action_id, user_id) WHERE user_id IS NOT NULL AND removed_at IS NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX action_assignees_email ON actions.action_assignees"
        " (tenant_id, action_id, lower(email)) WHERE email IS NOT NULL AND removed_at IS NULL"
    )
    op.execute(
        "CREATE INDEX action_assignees_person ON actions.action_assignees (tenant_id, user_id)"
        " WHERE removed_at IS NULL"
    )
    op.execute(
        "CREATE INDEX action_assignees_email_lookup ON actions.action_assignees"
        " (tenant_id, lower(email)) WHERE email IS NOT NULL AND removed_at IS NULL"
    )

    op.execute(
        "CREATE TABLE actions.evidence ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " action_id char(32) NOT NULL,"
        " kind text NOT NULL CHECK (kind IN ('photo', 'file', 'note')),"
        " note text CHECK (length(note) <= 4000),"
        " content_type text CHECK (length(content_type) <= 100),"
        " size integer CHECK (size BETWEEN 1 AND 10485760),"
        " file_name text CHECK (btrim(file_name) <> '' AND length(file_name) <= 255),"
        " storage_key text,"
        " state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'stored', 'removed')),"
        f" added_by {_opt('added_by')},"
        f" added_by_email {_email('added_by_email')},"
        " added_by_name text NOT NULL,"
        " added_at timestamptz NOT NULL DEFAULT now(),"
        f" removed_by {_opt('removed_by')},"
        " removed_at timestamptz,"
        " CHECK (kind <> 'note' OR coalesce(btrim(note), '') <> ''),"
        " CHECK (kind = 'note' OR (storage_key IS NOT NULL AND content_type IS NOT NULL"
        " AND size IS NOT NULL AND file_name IS NOT NULL)),"
        " FOREIGN KEY (tenant_id, action_id) REFERENCES actions.actions (tenant_id, id))"
    )
    op.execute("CREATE INDEX evidence_action ON actions.evidence (tenant_id, action_id)")

    op.execute(
        "CREATE TABLE actions.extensions ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " action_id char(32) NOT NULL,"
        f" requested_by {_opt('requested_by')},"
        f" requested_by_email {_email('requested_by_email')},"
        " requested_by_name text NOT NULL,"
        " requested_due_at timestamptz NOT NULL,"
        f" reason {_text('reason', 1000)},"
        " status text NOT NULL DEFAULT 'pending'"
        " CHECK (status IN ('pending', 'approved', 'rejected')),"
        f" decided_by {_opt('decided_by')},"
        " decided_by_name text,"
        " decided_at timestamptz,"
        " decision_note text CHECK (length(decision_note) <= 1000),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " CHECK (status = 'pending' OR decided_at IS NOT NULL),"
        " FOREIGN KEY (tenant_id, action_id) REFERENCES actions.actions (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX extensions_one_pending ON actions.extensions (tenant_id, action_id)"
        " WHERE status = 'pending'"
    )

    op.execute(
        "CREATE TABLE actions.activity_log ("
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
        " ON actions.activity_log (tenant_id, entity_type, entity_id)"
    )

    # Third parties sign in with a code sent to their email; codes and session tokens are stored
    # only as hashes (plan A12).
    op.execute(
        "CREATE TABLE actions.third_party_codes ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" email {_email('email')} NOT NULL,"
        " code_hash text NOT NULL,"
        " attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),"
        " expires_at timestamptz NOT NULL,"
        " used_at timestamptz,"
        " created_at timestamptz NOT NULL DEFAULT now())"
    )
    op.execute(
        "CREATE INDEX third_party_codes_email"
        " ON actions.third_party_codes (tenant_id, lower(email), created_at DESC)"
    )
    op.execute(
        "CREATE TABLE actions.third_party_sessions ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" email {_email('email')} NOT NULL,"
        " token_hash text NOT NULL,"
        " expires_at timestamptz NOT NULL,"
        " revoked_at timestamptz,"
        " created_at timestamptz NOT NULL DEFAULT now())"
    )
    op.execute(
        "CREATE UNIQUE INDEX third_party_sessions_token"
        " ON actions.third_party_sessions (tenant_id, token_hash)"
    )

    # Copies of submitted audits, for repeat detection and the notes on linked actions.
    op.execute(
        "CREATE TABLE actions.audit_results ("
        f" tenant_id {_id('tenant_id')},"
        f" audit_id {_id('audit_id')},"
        f" checklist_id {_id('checklist_id')},"
        f" location_id {_id('location_id')},"
        " report_no text NOT NULL,"
        " submitted_at timestamptz NOT NULL,"
        " data jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'),"
        " withdrawn boolean NOT NULL DEFAULT false,"
        " received_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, audit_id))"
    )
    op.execute(
        "CREATE INDEX audit_results_place ON actions.audit_results"
        " (tenant_id, checklist_id, location_id, submitted_at DESC)"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE actions.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE actions.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON actions.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON actions.{table} TO actions_app")
    op.execute("RESET ROLE")
    # Events out (action.changed) and in (audit.submitted, audit.reopened, audit.archived).
    for statement in outbox.upgrade_sql("actions", "actions_owner", "actions_app"):
        op.execute(statement)
    for statement in saved_views.upgrade_sql("actions", "actions_owner", "actions_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in saved_views.downgrade_sql("actions", "actions_owner"):
        op.execute(statement)
    for statement in outbox.downgrade_sql("actions", "actions_owner", "actions_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE actions_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE actions.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA actions FROM actions_app, actions_owner")
