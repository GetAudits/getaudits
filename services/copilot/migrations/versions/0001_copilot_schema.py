"""Copilot schema: roles, AI settings, usage and the activity log (feature 010 T1; FR-010-01 to
04; plan A9, A10).

`ai_settings` holds the tenant's AI switch and the accepted notice (one row per tenant, none
until an administrator first changes it: no row means off). `ai_usage` counts model tokens per
tenant and calendar month (UTC) and remembers when the 80 percent email went. `ai_usage_minute`
counts each person's AI requests per minute for the per person limit. Every table forces
row-level security on `app.tenant_id`.

Each activity log row also sends an `activity.recorded` event through the outbox, so the
platform's audit trail (009 T16) gets AI switch changes and notice acceptances.

Revision ID: 0001
Revises:
"""

from alembic import op
from getaudits_shared import outbox, trail

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["ai_settings", "ai_usage", "ai_usage_minute", "activity_log"]


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'copilot_owner') THEN
            CREATE ROLE copilot_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'copilot_app') THEN
            CREATE ROLE copilot_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE copilot_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE copilot_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'copilot_owner', 'MEMBER') THEN
            EXECUTE format('GRANT copilot_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA copilot TO copilot_owner")
    op.execute("REVOKE ALL ON SCHEMA copilot FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA copilot TO copilot_app")
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute(
        "CREATE TABLE copilot.ai_settings ("
        f" tenant_id {ID.format(col='tenant_id')} PRIMARY KEY,"
        " enabled boolean NOT NULL DEFAULT false,"
        # The notice text the administrator accepted (FR-010-01), by its version.
        " notice_version text CHECK (length(notice_version) <= 32),"
        f" accepted_by {OPT_ID.format(col='accepted_by')},"
        " accepted_at timestamptz,"
        f" updated_by {OPT_ID.format(col='updated_by')},"
        " updated_at timestamptz NOT NULL,"
        " CHECK (NOT enabled OR (notice_version IS NOT NULL AND accepted_at IS NOT NULL)))"
    )
    op.execute(
        "CREATE TABLE copilot.ai_usage ("
        f" tenant_id {ID.format(col='tenant_id')},"
        " month date NOT NULL CHECK (extract(day FROM month) = 1),"
        " input_tokens bigint NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),"
        " output_tokens bigint NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),"
        " requests integer NOT NULL DEFAULT 0 CHECK (requests >= 0),"
        " warned_at timestamptz,"
        " PRIMARY KEY (tenant_id, month))"
    )
    op.execute(
        "CREATE TABLE copilot.ai_usage_minute ("
        f" tenant_id {ID.format(col='tenant_id')},"
        f" user_id {ID.format(col='user_id')},"
        " minute timestamptz NOT NULL CHECK (minute = date_trunc('minute', minute)),"
        " count integer NOT NULL CHECK (count >= 0),"
        " PRIMARY KEY (tenant_id, user_id, minute))"
    )
    op.execute(
        "CREATE TABLE copilot.activity_log ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')},"
        f" user_id {OPT_ID.format(col='user_id')},"
        " user_name text,"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON copilot.activity_log (tenant_id, entity_type, entity_id)"
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE copilot.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE copilot.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON copilot.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    op.execute("GRANT SELECT, INSERT, UPDATE ON copilot.ai_settings TO copilot_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON copilot.ai_usage TO copilot_app")
    # Old minute rows are removed by the service once a minute has passed (A9): counters, not
    # business records (constitution Article 4 covers records people keep).
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON copilot.ai_usage_minute TO copilot_app")
    op.execute("GRANT SELECT, INSERT ON copilot.activity_log TO copilot_app")
    op.execute("RESET ROLE")
    for statement in outbox.upgrade_sql("copilot", "copilot_owner", "copilot_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE copilot_owner")
    for statement in trail.source_upgrade_sql("copilot"):
        op.execute(statement)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    for statement in trail.source_downgrade_sql("copilot"):
        op.execute(statement)
    op.execute("RESET ROLE")
    for statement in outbox.downgrade_sql("copilot", "copilot_owner", "copilot_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE copilot_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE copilot.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA copilot FROM copilot_app, copilot_owner")
