"""Due reminders (006 T10; plan A13).

`actions.tenants_with_reminders(now)` tells the timed sweeper which tenants have an action due
within 24 hours or overdue for less than 24 hours whose reminder was not sent for its current
due date. Like schedules' `tenants_with_missed` it returns tenant ids only and runs as the
no-login role `actions_job`, which reads only the columns it needs. The sweep itself runs in
each tenant's own transaction as `actions_app` and marks `due_soon_sent_for` and
`overdue_sent_for` with the due date it reminded about, so a moved date gets its own reminder.

Revision ID: 0005
Revises: 0004
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

COLUMNS = "tenant_id, status, archived, due_at, due_soon_sent_for, overdue_sent_for"
GRANTED = f"SELECT ({COLUMNS}) ON actions.actions"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'actions_job') THEN
            CREATE ROLE actions_job NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("actions_job", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'actions_job', 'MEMBER') THEN
            EXECUTE format('GRANT actions_job TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA actions TO actions_job")
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(f"GRANT {GRANTED} TO actions_job")
    op.execute(
        "CREATE POLICY reminders_job_lists_tenants ON actions.actions"
        " FOR SELECT TO actions_job USING (true)"
    )
    op.execute(
        "CREATE INDEX actions_due_open ON actions.actions (due_at)"
        " WHERE status IN (1, 2, 4) AND NOT archived AND due_at IS NOT NULL"
    )
    op.execute(
        """
        CREATE FUNCTION actions.tenants_with_reminders(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT a.tenant_id FROM actions.actions a
          WHERE a.status IN (1, 2, 4) AND NOT a.archived AND a.due_at IS NOT NULL
            AND (
              (a.due_at > p_now AND a.due_at <= p_now + interval '24 hours'
               AND a.due_soon_sent_for IS DISTINCT FROM a.due_at)
              OR (a.due_at <= p_now AND a.due_at > p_now - interval '24 hours'
               AND a.overdue_sent_for IS DISTINCT FROM a.due_at)
            )
          ORDER BY a.tenant_id
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION actions.tenants_with_reminders(timestamptz) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION actions.tenants_with_reminders(timestamptz) TO actions_app"
    )
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA actions TO actions_job")
    op.execute("ALTER FUNCTION actions.tenants_with_reminders(timestamptz) OWNER TO actions_job")
    op.execute("REVOKE CREATE ON SCHEMA actions FROM actions_job")


def downgrade() -> None:
    op.execute("ALTER FUNCTION actions.tenants_with_reminders(timestamptz) OWNER TO actions_owner")
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("DROP FUNCTION actions.tenants_with_reminders(timestamptz)")
    op.execute("DROP INDEX actions.actions_due_open")
    op.execute("DROP POLICY reminders_job_lists_tenants ON actions.actions")
    op.execute(f"REVOKE {GRANTED} FROM actions_job")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA actions FROM actions_job")
