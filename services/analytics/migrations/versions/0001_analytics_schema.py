"""Analytics schema: roles, fact copies of audits, answers and actions, home layouts, settings,
outbox and inbox (feature 007 T7; plan A8, A9, A12, A19).

Audits, actions, companies, locations and checklists live in other services, so their ids here
are checked 32-character ids without a database link (ADR-002). Every table forces row-level
security on `app.tenant_id`.

Fact rows are copies of other services' records (plan A8, constitution check Article 4): a
reopened or archived audit's rows are removed and rebuilt from the source when it is submitted
or restored again, so `analytics_app` may delete from `audit_facts` and `answer_facts` only.
Layouts and settings are updated, never deleted.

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
TABLES = ["audit_facts", "answer_facts", "action_facts", "dashboard_layouts", "settings"]
GRANTS = {
    "audit_facts": "SELECT, INSERT, UPDATE, DELETE",
    "answer_facts": "SELECT, INSERT, UPDATE, DELETE",
    "action_facts": "SELECT, INSERT, UPDATE",
    "dashboard_layouts": "SELECT, INSERT, UPDATE",
    "settings": "SELECT, INSERT, UPDATE",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def _text(col: str, size: int, *, required: bool = False) -> str:
    if required:
        return f"text NOT NULL CHECK (btrim({col}) <> '' AND length({col}) <= {size})"
    return f"text CHECK (length({col}) <= {size})"


IDS = "text[] NOT NULL DEFAULT '{}'"
LABELS = "text[] NOT NULL DEFAULT '{}'"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analytics_owner') THEN
            CREATE ROLE analytics_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analytics_app') THEN
            CREATE ROLE analytics_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE analytics_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE analytics_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'analytics_owner', 'MEMBER') THEN
            EXECUTE format('GRANT analytics_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA analytics TO analytics_owner")
    op.execute("REVOKE ALL ON SCHEMA analytics FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA analytics TO analytics_app")
    op.execute("SET LOCAL ROLE analytics_owner")

    # One row per audit, submitted or (plan A19) in progress; spec Data, plan A8.
    op.execute(
        "CREATE TABLE analytics.audit_facts ("
        f" tenant_id {_id('tenant_id')},"
        f" audit_id {_id('audit_id')},"
        " status text NOT NULL CHECK (status IN ('in_progress', 'submitted')),"
        f" report_no {_text('report_no', 32, required=True)},"
        f" company_id {_id('company_id')},"
        f" company_name {_text('company_name', 200)},"
        f" location_id {_id('location_id')},"
        f" location_name {_text('location_name', 200)},"
        f" checklist_id {_id('checklist_id')},"
        f" checklist_name {_text('checklist_name', 200)},"
        f" version_id {_opt('version_id')},"
        " version_number integer CHECK (version_number >= 1),"
        " checklist_kind text NOT NULL DEFAULT 'audit' CHECK (checklist_kind IN"
        " ('audit', 'incident')),"
        f" department_ids {IDS},"
        f" checklist_tag_ids {IDS},"
        f" auditor_id {_opt('auditor_id')},"
        f" auditor_name {_text('auditor_name', 200)},"
        " audit_date date NOT NULL,"
        f" time_zone {_text('time_zone', 64, required=True)},"
        " started_at timestamptz,"
        " submitted_at timestamptz,"
        f" occurrence_id {_opt('occurrence_id')},"
        " occurrence_starts_at timestamptz,"
        " percentage numeric(6, 2) CHECK (percentage BETWEEN 0 AND 100),"
        " score numeric(12, 2),"
        " max_score numeric(12, 2),"
        f" rating {_text('rating', 32)},"
        " failed_count integer NOT NULL DEFAULT 0 CHECK (failed_count >= 0),"
        f" incident_category {_text('incident_category', 500)},"
        f" incident_category_id {_text('incident_category_id', 64)},"
        f" incident_severity {_text('incident_severity', 500)},"
        f" incident_severity_id {_text('incident_severity_id', 64)},"
        f" incident_classification {_text('incident_classification', 500)},"
        f" incident_classification_id {_text('incident_classification_id', 64)},"
        # The time of the last applied event, so a late older event never undoes a newer one.
        " changed_at timestamptz NOT NULL,"
        " CHECK (status <> 'submitted' OR submitted_at IS NOT NULL),"
        " PRIMARY KEY (tenant_id, audit_id))"
    )
    for name, columns in (
        ("audit_facts_date", "tenant_id, audit_date"),
        ("audit_facts_location", "tenant_id, location_id, audit_date"),
        ("audit_facts_checklist", "tenant_id, checklist_id, audit_date"),
    ):
        op.execute(f"CREATE INDEX {name} ON analytics.audit_facts ({columns})")

    # One row per answered question of a submitted audit; removed with its audit (plan A8).
    op.execute(
        "CREATE TABLE analytics.answer_facts ("
        f" tenant_id {_id('tenant_id')},"
        f" audit_id {_id('audit_id')},"
        f" question_id {_text('question_id', 64, required=True)},"
        f" checklist_id {_id('checklist_id')},"
        f" question_text {_text('question_text', 2000)},"
        f" section_id {_text('section_id', 64)},"
        f" section_title {_text('section_title', 500)},"
        f" question_type {_text('question_type', 32, required=True)},"
        f" option_ids {LABELS},"
        f" option_labels {LABELS},"
        f" value_text {_text('value_text', 500)},"
        " value_number numeric,"
        " score numeric(12, 2),"
        " max_score numeric(12, 2),"
        " failed boolean NOT NULL DEFAULT false,"
        " not_applicable boolean NOT NULL DEFAULT false,"
        f" comment {_text('comment', 2000)},"
        " PRIMARY KEY (tenant_id, audit_id, question_id),"
        " FOREIGN KEY (tenant_id, audit_id) REFERENCES analytics.audit_facts (tenant_id, audit_id)"
        " ON DELETE CASCADE)"
    )
    op.execute(
        "CREATE INDEX answer_facts_question ON analytics.answer_facts"
        " (tenant_id, checklist_id, question_id)"
    )

    # The latest state of each action, from `action.changed` (plan A3, A8).
    op.execute(
        "CREATE TABLE analytics.action_facts ("
        f" tenant_id {_id('tenant_id')},"
        f" action_id {_id('action_id')},"
        f" number {_text('number', 32, required=True)},"
        f" title {_text('title', 500)},"
        f" status {_text('status', 32, required=True)},"
        f" priority {_text('priority', 100)},"
        " due_at timestamptz,"
        f" time_zone {_text('time_zone', 64)},"
        f" company_id {_opt('company_id')},"
        f" company_name {_text('company_name', 200)},"
        f" location_id {_opt('location_id')},"
        f" location_name {_text('location_name', 200)},"
        f" checklist_id {_opt('checklist_id')},"
        f" checklist_name {_text('checklist_name', 200)},"
        f" audit_id {_opt('audit_id')},"
        f" report_no {_text('report_no', 32)},"
        f" question_id {_text('question_id', 64)},"
        f" assignee_ids {IDS},"
        f" assignee_names {LABELS},"
        " raised_at timestamptz NOT NULL,"
        " closed_at timestamptz,"
        " repeat boolean NOT NULL DEFAULT false,"
        " pending_due_at timestamptz,"
        " archived boolean NOT NULL DEFAULT false,"
        " changed_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, action_id))"
    )
    op.execute(
        "CREATE INDEX action_facts_status ON analytics.action_facts (tenant_id, status, due_at)"
    )

    # Home panels per user (plan A12).
    op.execute(
        "CREATE TABLE analytics.dashboard_layouts ("
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_id('user_id')},"
        f" visible {LABELS},"
        f" hidden {LABELS},"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, user_id))"
    )

    # One row per tenant (plan A19).
    op.execute(
        "CREATE TABLE analytics.settings ("
        f" tenant_id {_id('tenant_id')} PRIMARY KEY,"
        " include_in_progress boolean NOT NULL DEFAULT false,"
        f" updated_by {_opt('updated_by')},"
        " updated_at timestamptz NOT NULL DEFAULT now())"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE analytics.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE analytics.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON analytics.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON analytics.{table} TO analytics_app")
    op.execute("RESET ROLE")
    # Events in (audit.*, action.changed) through the inbox; the outbox comes with the helper.
    for statement in outbox.upgrade_sql("analytics", "analytics_owner", "analytics_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("analytics", "analytics_owner", "analytics_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE analytics_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE analytics.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA analytics FROM analytics_app, analytics_owner")
