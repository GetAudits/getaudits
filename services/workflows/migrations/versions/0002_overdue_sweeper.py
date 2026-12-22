"""The overdue sweeper's tenant list (009 T3; plan A6).

`workflows.tenants_with_overdue(now)` tells the timed sweeper which tenants have a pending
approval whose level passed its due time without a notice yet. Like notifications'
`tenants_with_sweep_work`, it returns tenant ids only, runs as the no-login role `workflows_job`
and reads only the columns it needs; the sweep itself runs in each tenant's own transaction as
`workflows_app`.

Revision ID: 0002
Revises: 0001
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

FUNCTION = "workflows.tenants_with_overdue(timestamptz)"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'workflows_job') THEN
            CREATE ROLE workflows_job NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB
              NOCREATEROLE NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("workflows_job", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'workflows_job', 'MEMBER') THEN
            EXECUTE format('GRANT workflows_job TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA workflows TO workflows_job")
    op.execute("SET LOCAL ROLE workflows_owner")
    # The sweeper's tenant list: only these columns, every tenant, read only.
    op.execute(
        "GRANT SELECT (tenant_id, status, level_due_at, notified_overdue_at)"
        " ON workflows.approvals TO workflows_job"
    )
    op.execute(
        "CREATE POLICY sweep_job_lists_tenants ON workflows.approvals"
        " FOR SELECT TO workflows_job USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION workflows.tenants_with_overdue(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT a.tenant_id FROM workflows.approvals a
          WHERE a.status = 'pending' AND a.level_due_at <= p_now
            AND a.notified_overdue_at IS NULL
          ORDER BY 1
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO workflows_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA workflows TO workflows_job")
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO workflows_job")
    op.execute("REVOKE CREATE ON SCHEMA workflows FROM workflows_job")


def downgrade() -> None:
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO workflows_owner")
    op.execute("SET LOCAL ROLE workflows_owner")
    op.execute(f"DROP FUNCTION {FUNCTION}")
    op.execute("DROP POLICY sweep_job_lists_tenants ON workflows.approvals")
    op.execute(
        "REVOKE SELECT (tenant_id, status, level_due_at, notified_overdue_at)"
        " ON workflows.approvals FROM workflows_job"
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA workflows FROM workflows_job")
