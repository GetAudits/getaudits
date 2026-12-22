"""Which tenants the daily extension visits (feature 004 T15; plan A1).

Row-level security keeps `schedules_app` inside one tenant, so the job cannot see which tenants
have schedules to extend. `schedules.tenants_to_extend(until)` answers that with tenant ids only.
It runs as `schedules_job`, a role that cannot sign in, has no rights of its own beyond this, and
reads only three columns of `schedules.schedules` through a policy of its own. Everything else
the job does runs inside one tenant's transaction as `schedules_app`, as before.

Revision ID: 0004
Revises: 0003
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'schedules_job') THEN
            CREATE ROLE schedules_job NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("schedules_job", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'schedules_job', 'MEMBER') THEN
            EXECUTE format('GRANT schedules_job TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA schedules TO schedules_job")
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute(
        "GRANT SELECT (tenant_id, status, horizon_until) ON schedules.schedules TO schedules_job"
    )
    op.execute(
        "CREATE POLICY extend_job_lists_tenants ON schedules.schedules"
        " FOR SELECT TO schedules_job USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION schedules.tenants_to_extend(p_until date)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT s.tenant_id FROM schedules.schedules s
          WHERE s.status = 1 AND s.horizon_until < p_until
          ORDER BY s.tenant_id
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION schedules.tenants_to_extend(date) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION schedules.tenants_to_extend(date) TO schedules_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA schedules TO schedules_job")
    op.execute("ALTER FUNCTION schedules.tenants_to_extend(date) OWNER TO schedules_job")
    op.execute("REVOKE CREATE ON SCHEMA schedules FROM schedules_job")


def downgrade() -> None:
    op.execute("ALTER FUNCTION schedules.tenants_to_extend(date) OWNER TO schedules_owner")
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("DROP FUNCTION schedules.tenants_to_extend(date)")
    op.execute("DROP POLICY extend_job_lists_tenants ON schedules.schedules")
    op.execute("REVOKE ALL ON schedules.schedules FROM schedules_job")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA schedules FROM schedules_job")
