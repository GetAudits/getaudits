"""Workflows schema: roles, workflows, approvals and their steps, the activity log, outbox and
inbox (feature 009 T2; FR-009-01 to 07; plan A2 to A6).

Companies, locations, checklists, departments, users and roles live in other services, so their
ids here are checked 32-character ids without a database link (ADR-002). Every table forces
row-level security on `app.tenant_id`. Nothing is ever deleted (constitution Article 4):
`workflows_app` may only select, insert and update, and the activity log is append only.

An approval keeps a copy of its workflow's chain when it starts, so a later change to the
workflow applies only to approvals started after it (BR-009-02).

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
IDS = (
    "text[] NOT NULL DEFAULT '{{}}' CHECK (cardinality({col}) <= {most}"
    " AND array_to_string({col}, ',') ~ '^([0-9a-f]{{32}}(,[0-9a-f]{{32}})*)?$')"
)
LABELS = (
    "text[] NOT NULL DEFAULT '{{}}' CHECK (cardinality({col}) <= 50"
    " AND array_position({col}, NULL) IS NULL)"
)
SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["workflows", "approvals", "approval_steps", "activity_log"]
GRANTS = {
    "workflows": "SELECT, INSERT, UPDATE",
    "approvals": "SELECT, INSERT, UPDATE",
    "approval_steps": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def _ids(col: str, most: int = 500) -> str:
    return IDS.format(col=col, most=most)


def _name(col: str, most: int) -> str:
    return f"text NOT NULL CHECK (btrim({col}) <> '' AND length({col}) <= {most})"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'workflows_owner') THEN
            CREATE ROLE workflows_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'workflows_app') THEN
            CREATE ROLE workflows_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE workflows_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE workflows_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'workflows_owner', 'MEMBER') THEN
            EXECUTE format('GRANT workflows_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA workflows TO workflows_owner")
    op.execute("REVOKE ALL ON SCHEMA workflows FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA workflows TO workflows_app")
    op.execute("SET LOCAL ROLE workflows_owner")

    # FR-009-02: name, kind, scope (empty means all), conditions (all must hold) and a chain of
    # 1 to 5 levels. Each level (checked by the API) names approvers (users, roles or the
    # submitter's manager), one or all of them, a due time in hours and whether a signature is
    # required. The chain is kept whole, so an edit replaces it and the activity log keeps the
    # one before. Status 1 active, 2 archived. `version` guards concurrent edits.
    op.execute(
        "CREATE TABLE workflows.workflows ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        " kind text NOT NULL CHECK (kind IN ('audit', 'action')),"
        f" name {_name('name', 120)},"
        f" company_ids {_ids('company_ids')},"
        f" location_ids {_ids('location_ids')},"
        f" checklist_ids {_ids('checklist_ids')},"
        f" department_ids {_ids('department_ids')},"
        # Whose submissions it applies to, by role (the recorded Submitted by column).
        f" submitter_role_ids {_ids('submitter_role_ids', 100)},"
        " score_below numeric(5, 2) CHECK (score_below > 0 AND score_below <= 100),"
        " any_failed boolean NOT NULL DEFAULT false,"
        f" priorities {LABELS.format(col='priorities')},"
        f" action_types {LABELS.format(col='action_types')},"
        " levels jsonb NOT NULL CHECK (jsonb_typeof(levels) = 'array'"
        " AND jsonb_array_length(levels) BETWEEN 1 AND 5),"
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " version integer NOT NULL DEFAULT 1 CHECK (version >= 1),"
        f" created_by {_opt('created_by')},"
        " created_by_name text CHECK (length(created_by_name) <= 200),"
        " created_at timestamptz NOT NULL,"
        f" updated_by {_opt('updated_by')},"
        " updated_by_name text CHECK (length(updated_by_name) <= 200),"
        " updated_at timestamptz NOT NULL,"
        " archived_at timestamptz,"
        " PRIMARY KEY (tenant_id, id),"
        # Audit conditions and action conditions belong to their kind.
        " CHECK (kind = 'audit' OR (score_below IS NULL AND NOT any_failed)),"
        " CHECK (kind = 'action' OR (cardinality(priorities) = 0"
        " AND cardinality(action_types) = 0)),"
        " CHECK ((status = 2) = (archived_at IS NOT NULL)))"
    )
    op.execute(
        "CREATE UNIQUE INDEX workflows_active_name ON workflows.workflows"
        " (tenant_id, kind, lower(btrim(name))) WHERE status = 1"
    )
    op.execute(
        "CREATE INDEX workflows_list ON workflows.workflows (tenant_id, kind, status, updated_at)"
    )

    # An approval of one audit or action (FR-009-03 to 06). `chain` is the workflow's levels
    # when it started (BR-009-02); `approver_ids` are the current level's approvers, resolved
    # when the level started (plan A4); at most one pending approval per record.
    op.execute(
        "CREATE TABLE workflows.approvals ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" workflow_id {_id('workflow_id')},"
        " workflow_name text NOT NULL CHECK (length(workflow_name) <= 120),"
        " kind text NOT NULL CHECK (kind IN ('audit', 'action')),"
        f" record_id {_id('record_id')},"
        " reference text NOT NULL CHECK (length(reference) <= 64),"
        f" company_id {_opt('company_id')},"
        f" location_id {_opt('location_id')},"
        f" checklist_id {_opt('checklist_id')},"
        f" department_ids {_ids('department_ids')},"
        f" submitted_by {_opt('submitted_by')},"
        " submitted_by_name text CHECK (length(submitted_by_name) <= 200),"
        " chain jsonb NOT NULL CHECK (jsonb_typeof(chain) = 'array'"
        " AND jsonb_array_length(chain) BETWEEN 1 AND 5),"
        " status text NOT NULL DEFAULT 'pending'"
        " CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled')),"
        " current_level smallint NOT NULL DEFAULT 1 CHECK (current_level BETWEEN 1 AND 5),"
        f" approver_ids {_ids('approver_ids')},"
        " level_started_at timestamptz NOT NULL,"
        " level_due_at timestamptz NOT NULL,"
        " notified_overdue_at timestamptz,"
        " started_at timestamptz NOT NULL,"
        " decided_at timestamptz,"
        " updated_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, id),"
        " CHECK ((status = 'pending') = (decided_at IS NULL)),"
        " FOREIGN KEY (tenant_id, workflow_id) REFERENCES workflows.workflows (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX approvals_one_pending ON workflows.approvals"
        " (tenant_id, kind, record_id) WHERE status = 'pending'"
    )
    op.execute(
        "CREATE INDEX approvals_pending ON workflows.approvals (tenant_id, level_due_at)"
        " WHERE status = 'pending'"
    )
    op.execute("CREATE INDEX approvals_record ON workflows.approvals (tenant_id, kind, record_id)")
    op.execute(
        "CREATE INDEX approvals_workflow ON workflows.approvals (tenant_id, workflow_id, status)"
    )

    # Each decision on a level (FR-009-06): approved, rejected, or skipped for the submitter
    # (BR-009-01). A signature is a stored image key (plan A5).
    op.execute(
        "CREATE TABLE workflows.approval_steps ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" approval_id {_id('approval_id')},"
        " level smallint NOT NULL CHECK (level BETWEEN 1 AND 5),"
        f" approver_id {_opt('approver_id')},"
        " approver_name text CHECK (length(approver_name) <= 200),"
        " decision text NOT NULL CHECK (decision IN ('approved', 'rejected', 'skipped')),"
        " comment text CHECK (length(comment) <= 2000),"
        " signature_key text CHECK (length(signature_key) <= 512),"
        " decided_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, id),"
        " CHECK (decision <> 'rejected' OR btrim(coalesce(comment, '')) <> ''),"
        " FOREIGN KEY (tenant_id, approval_id) REFERENCES workflows.approvals (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX approval_steps_once ON workflows.approval_steps"
        " (tenant_id, approval_id, level, approver_id) WHERE approver_id IS NOT NULL"
    )

    op.execute(
        "CREATE TABLE workflows.activity_log ("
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
        " ON workflows.activity_log (tenant_id, entity_type, entity_id)"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE workflows.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE workflows.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON workflows.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON workflows.{table} TO workflows_app")
    op.execute("RESET ROLE")
    # Events out (approval.*) and in (audit.submitted, action.changed; T3).
    for statement in outbox.upgrade_sql("workflows", "workflows_owner", "workflows_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("workflows", "workflows_owner", "workflows_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE workflows_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE workflows.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA workflows FROM workflows_app, workflows_owner")
