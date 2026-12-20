"""Action copies and the notifications sweeper (006 T25; FR-006-35, 36; plan A13, A18).

Custom notifications on actions fire on "overdue by more than N days" and escalate after N hours
without the action moving. Actions belong to the actions service (ADR-002), so this service keeps
a copy of each action's state from `action.changed`: status, due time, scope ids, assignees and
when it last moved. `notifications.tenants_with_sweep_work(now)` tells the timed sweeper which
tenants have in-app items past 90 days or open overdue action copies while an enabled action
notification exists. Like schedules' `tenants_with_missed`, it returns tenant ids only, runs as
the no-login role `notifications_job` and reads only the columns it needs; the sweep itself runs
in each tenant's own transaction as `notifications_app`.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
FUNCTION = "notifications.tenants_with_sweep_work(timestamptz)"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'notifications_job') THEN
            CREATE ROLE notifications_job NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB
              NOCREATEROLE NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(
        "ALTER ROLE notifications_job NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE"
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'notifications_job', 'MEMBER') THEN
            EXECUTE format('GRANT notifications_job TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA notifications TO notifications_job")
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(
        "CREATE TABLE notifications.action_copies ("
        f" tenant_id {ID.format(col='tenant_id')},"
        f" action_id {ID.format(col='action_id')},"
        " number text NOT NULL DEFAULT '' CHECK (length(number) <= 40),"
        " title text NOT NULL DEFAULT '' CHECK (length(title) <= 300),"
        " status text NOT NULL CHECK (length(status) BETWEEN 1 AND 40),"
        " archived boolean NOT NULL DEFAULT false,"
        " due_at timestamptz,"
        " time_zone text CHECK (length(time_zone) <= 64),"
        f" company_id {OPT_ID.format(col='company_id')},"
        f" location_id {OPT_ID.format(col='location_id')},"
        " location_name text CHECK (length(location_name) <= 200),"
        f" checklist_id {OPT_ID.format(col='checklist_id')},"
        " assignee_ids text[] NOT NULL DEFAULT '{}',"
        " moved_at timestamptz NOT NULL,"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, action_id))"
    )
    op.execute(
        "CREATE INDEX action_copies_open_due ON notifications.action_copies (due_at)"
        " WHERE status <> 'closed' AND NOT archived AND due_at IS NOT NULL"
    )
    op.execute("ALTER TABLE notifications.action_copies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications.action_copies FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON notifications.action_copies "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON notifications.action_copies TO notifications_app")

    # The sweeper's tenant list: only these columns, every tenant, read only.
    op.execute(
        "GRANT SELECT (tenant_id, status, archived, due_at)"
        " ON notifications.action_copies TO notifications_job"
    )
    op.execute(
        "GRANT SELECT (tenant_id, feature, enabled, archived)"
        " ON notifications.custom_notifications TO notifications_job"
    )
    op.execute("GRANT SELECT (tenant_id, created_at) ON notifications.items TO notifications_job")
    for table in ("action_copies", "custom_notifications", "items"):
        op.execute(
            f"CREATE POLICY sweep_job_lists_tenants ON notifications.{table}"
            " FOR SELECT TO notifications_job USING (true)"
        )
    op.execute(
        """
        CREATE FUNCTION notifications.tenants_with_sweep_work(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT i.tenant_id FROM notifications.items i
          WHERE i.created_at < p_now - interval '90 days'
          UNION
          SELECT a.tenant_id FROM notifications.action_copies a
          WHERE a.status <> 'closed' AND NOT a.archived AND a.due_at IS NOT NULL
            AND a.due_at <= p_now
            AND EXISTS (SELECT 1 FROM notifications.custom_notifications c
                        WHERE c.tenant_id = a.tenant_id AND c.feature = 'actions'
                          AND c.enabled AND NOT c.archived)
          ORDER BY 1
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO notifications_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA notifications TO notifications_job")
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO notifications_job")
    op.execute("REVOKE CREATE ON SCHEMA notifications FROM notifications_job")


def downgrade() -> None:
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO notifications_owner")
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(f"DROP FUNCTION {FUNCTION}")
    for table in ("action_copies", "custom_notifications", "items"):
        op.execute(f"DROP POLICY sweep_job_lists_tenants ON notifications.{table}")
    op.execute(
        "REVOKE SELECT (tenant_id, created_at) ON notifications.items FROM notifications_job"
    )
    op.execute(
        "REVOKE SELECT (tenant_id, feature, enabled, archived)"
        " ON notifications.custom_notifications FROM notifications_job"
    )
    op.execute("DROP TABLE notifications.action_copies")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA notifications FROM notifications_job")
