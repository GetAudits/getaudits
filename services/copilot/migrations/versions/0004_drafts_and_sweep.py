"""Chat draft cards and the daily sweep (feature 010 T8; FR-010-09, 12, 13; plan A15).

`copilot.messages.drafts` keeps the checklist drafts an answer offers (FR-010-13), so a
conversation opened again still shows its draft cards.

`copilot.tenants_with_sweep_work(now)` tells the daily sweeper which tenants have a
conversation untouched for 90 days or a conversion whose 24 hours have passed with its files
still there. Like workflows' `tenants_with_overdue`, it returns tenant ids only, runs as the
no-login role `copilot_job` and reads only the columns it needs; the sweep itself runs in each
tenant's own transaction as `copilot_app`.

Revision ID: 0004
Revises: 0003
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

FUNCTION = "copilot.tenants_with_sweep_work(timestamptz)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute(
        "ALTER TABLE copilot.messages ADD COLUMN drafts jsonb NOT NULL DEFAULT '[]'"
        " CHECK (jsonb_typeof(drafts) = 'array')"
    )
    op.execute("RESET ROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'copilot_job') THEN
            CREATE ROLE copilot_job NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB
              NOCREATEROLE NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("copilot_job", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'copilot_job', 'MEMBER') THEN
            EXECUTE format('GRANT copilot_job TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA copilot TO copilot_job")
    op.execute("SET LOCAL ROLE copilot_owner")
    # The sweeper's tenant list: only these columns, every tenant, read only.
    op.execute("GRANT SELECT (tenant_id, updated_at) ON copilot.conversations TO copilot_job")
    op.execute(
        "GRANT SELECT (tenant_id, expires_at, files_deleted_at) ON copilot.conversions"
        " TO copilot_job"
    )
    for table in ("conversations", "conversions"):
        op.execute(
            f"CREATE POLICY sweep_job_lists_tenants ON copilot.{table}"
            " FOR SELECT TO copilot_job USING (true)"
        )
    op.execute(
        """
        CREATE FUNCTION copilot.tenants_with_sweep_work(p_now timestamptz)
          RETURNS SETOF text
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT c.tenant_id FROM copilot.conversations c
          WHERE c.updated_at < p_now - interval '90 days'
          UNION
          SELECT v.tenant_id FROM copilot.conversions v
          WHERE v.files_deleted_at IS NULL AND v.expires_at <= p_now
          ORDER BY 1
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO copilot_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA copilot TO copilot_job")
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO copilot_job")
    op.execute("REVOKE CREATE ON SCHEMA copilot FROM copilot_job")


def downgrade() -> None:
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO copilot_owner")
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute(f"DROP FUNCTION {FUNCTION}")
    for table in ("conversations", "conversions"):
        op.execute(f"DROP POLICY sweep_job_lists_tenants ON copilot.{table}")
    op.execute(
        "REVOKE SELECT (tenant_id, expires_at, files_deleted_at) ON copilot.conversions"
        " FROM copilot_job"
    )
    op.execute("REVOKE SELECT (tenant_id, updated_at) ON copilot.conversations FROM copilot_job")
    op.execute("ALTER TABLE copilot.messages DROP COLUMN drafts")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA copilot FROM copilot_job")
