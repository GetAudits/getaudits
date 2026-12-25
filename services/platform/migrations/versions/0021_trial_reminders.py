"""Emails before a free trial ends (feature 022 T5; FR-022-05).

- `trial_reminders` keeps one row per tenant and kind of email sent, so each is sent once. A
  tenant table like any other (forced row-level security); rows are never deleted (Article 4).
- `platform.trials_ending(now)` returns the ids of tenants on a trial that ends within the next
  five days or ended in the last three, and nothing else. The daily job runs as `platform_app`,
  which cannot see other tenants, so the function is owned by `platform_trials`, a role without
  login that may read only a plan's tenant, source and end.

Revision ID: 0021
Revises: 0020
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
FUNCTION = "platform.trials_ending(timestamptz)"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_trials') THEN
            CREATE ROLE platform_trials NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("platform_trials", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'platform_trials', 'MEMBER') THEN
            EXECUTE format('GRANT platform_trials TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA platform TO platform_trials")

    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.trial_reminders ("
        " tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),"
        " kind text NOT NULL CHECK (kind IN ('four_days', 'one_day', 'ended')),"
        " sent_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, kind))"
    )
    op.execute("ALTER TABLE platform.trial_reminders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.trial_reminders FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.trial_reminders "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT ON platform.trial_reminders TO platform_app")
    op.execute(
        "GRANT SELECT (tenant_id, source, expires_at) ON platform.tenant_plans TO platform_trials"
    )
    op.execute(
        "CREATE POLICY trials_read_plans ON platform.tenant_plans"
        " FOR SELECT TO platform_trials USING (source = 'trial')"
    )
    op.execute(
        """
        CREATE FUNCTION platform.trials_ending(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT p.tenant_id FROM platform.tenant_plans p
          WHERE p.source = 'trial'
            AND p.expires_at < p_now + interval '5 days'
            AND p.expires_at > p_now - interval '3 days'
          ORDER BY p.tenant_id
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO platform_app")
    op.execute("RESET ROLE")
    op.execute("GRANT CREATE ON SCHEMA platform TO platform_trials")
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO platform_trials")
    op.execute("REVOKE CREATE ON SCHEMA platform FROM platform_trials")


def downgrade() -> None:
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO platform_owner")
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(f"DROP FUNCTION {FUNCTION}")
    op.execute("DROP POLICY trials_read_plans ON platform.tenant_plans")
    op.execute(
        "REVOKE SELECT (tenant_id, source, expires_at) ON platform.tenant_plans"
        " FROM platform_trials"
    )
    op.execute("DROP TABLE platform.trial_reminders")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA platform FROM platform_trials")
