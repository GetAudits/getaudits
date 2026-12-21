"""Action schedules (feature 009 T23; FR-009-29, FR-009-30; AC-009-08; plan A14).

- `actions.action_schedules`: a title, an action configuration, one location (names and time
  zone copied from the platform, ADR-002), optional assignees and priority, a pattern (daily,
  weekly on chosen days, or monthly on a day), a start and optional end date, and how many days
  before the due date the action is raised. 1 active, 2 archived; nothing is deleted.
- `actions.schedule_runs`: one row per schedule and due date, the key that makes the sweeper
  raise each due date's action once however often it runs, with the action it raised.
- `actions.actions` gains `schedule_id` and `scheduled_for`, and source `schedule`.
- `actions.tenants_with_schedules(now)` tells the timed sweeper which tenants have an active
  schedule; like `tenants_with_reminders` it returns tenant ids only and runs as `actions_job`.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
TABLES = {"action_schedules": "SELECT, INSERT, UPDATE", "schedule_runs": "SELECT, INSERT, UPDATE"}
JOB_COLUMNS = "tenant_id, status, start_date, end_date"
GRANTED = f"SELECT ({JOB_COLUMNS}) ON actions.action_schedules"


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(
        "CREATE TABLE actions.action_schedules ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        " title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),"
        " description text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),"
        f" configuration_id {_id('configuration_id')},"
        f" company_id {_id('company_id')},"
        " company_name text NOT NULL,"
        f" location_id {_id('location_id')},"
        " location_name text NOT NULL,"
        " time_zone text NOT NULL CHECK (length(time_zone) BETWEEN 1 AND 64),"
        # People chosen as assignees, with their names copied when saved: [{user_id, name}].
        " assignees jsonb NOT NULL DEFAULT '[]'"
        " CHECK (jsonb_typeof(assignees) = 'array' AND jsonb_array_length(assignees) <= 20),"
        " priority_id text CHECK (length(priority_id) BETWEEN 1 AND 64),"
        " frequency text NOT NULL CHECK (frequency IN ('daily', 'weekly', 'monthly')),"
        # ISO weekdays, 1 Monday to 7 Sunday; weekly needs at least one.
        " weekdays smallint[] NOT NULL DEFAULT '{}' CHECK (weekdays <@ '{1,2,3,4,5,6,7}'),"
        # Monthly: the day of the month; a short month uses its last day.
        " month_day smallint CHECK (month_day BETWEEN 1 AND 31),"
        " start_date date NOT NULL,"
        " end_date date,"
        " lead_days smallint NOT NULL DEFAULT 0 CHECK (lead_days BETWEEN 0 AND 30),"
        # 1 active, 2 archived.
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " revision integer NOT NULL DEFAULT 0 CHECK (revision >= 0),"
        f" created_by {_opt('created_by')},"
        " created_by_name text NOT NULL,"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id),"
        " CHECK (end_date IS NULL OR end_date >= start_date),"
        " CHECK (frequency <> 'weekly' OR cardinality(weekdays) >= 1),"
        " CHECK (frequency <> 'monthly' OR month_day IS NOT NULL),"
        " FOREIGN KEY (tenant_id, configuration_id)"
        " REFERENCES actions.configurations (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX action_schedules_list ON actions.action_schedules"
        " (tenant_id, status, lower(title), id)"
    )
    op.execute(
        "CREATE TABLE actions.schedule_runs ("
        f" tenant_id {_id('tenant_id')},"
        f" schedule_id {_id('schedule_id')},"
        " due_date date NOT NULL,"
        f" action_id {_opt('action_id')},"
        # Why no action was raised for the due date, when none was.
        " skipped text CHECK (length(skipped) <= 200),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, schedule_id, due_date),"
        " FOREIGN KEY (tenant_id, schedule_id) REFERENCES actions.action_schedules (tenant_id, id))"
    )
    op.execute(
        "ALTER TABLE actions.actions"
        f" ADD COLUMN schedule_id {_opt('schedule_id')},"
        " ADD COLUMN scheduled_for date,"
        " DROP CONSTRAINT actions_source_check,"
        " ADD CONSTRAINT actions_source_check"
        " CHECK (source IN ('audit', 'ad_hoc', 'automatic', 'schedule')),"
        " ADD CONSTRAINT actions_schedule_source"
        " CHECK ((source = 'schedule') = (schedule_id IS NOT NULL AND scheduled_for IS NOT NULL))"
    )
    op.execute(
        "CREATE INDEX actions_by_schedule ON actions.actions"
        " (tenant_id, schedule_id, scheduled_for) WHERE schedule_id IS NOT NULL"
    )
    for table, privileges in TABLES.items():
        op.execute(f"ALTER TABLE actions.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE actions.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON actions.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"GRANT {privileges} ON actions.{table} TO actions_app")

    # The timed sweeper's tenant list (as 0005): tenant ids only, read as `actions_job`.
    op.execute(f"GRANT {GRANTED} TO actions_job")
    op.execute(
        "CREATE POLICY schedules_job_lists_tenants ON actions.action_schedules"
        " FOR SELECT TO actions_job USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION actions.tenants_with_schedules(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT s.tenant_id FROM actions.action_schedules s
          WHERE s.status = 1
            AND s.start_date <= (p_now + interval '32 days')::date
            AND (s.end_date IS NULL OR s.end_date >= (p_now - interval '1 day')::date)
          ORDER BY s.tenant_id
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION actions.tenants_with_schedules(timestamptz) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION actions.tenants_with_schedules(timestamptz) TO actions_app"
    )
    op.execute("RESET ROLE")
    op.execute("GRANT CREATE ON SCHEMA actions TO actions_job")
    op.execute("ALTER FUNCTION actions.tenants_with_schedules(timestamptz) OWNER TO actions_job")
    op.execute("REVOKE CREATE ON SCHEMA actions FROM actions_job")


def downgrade() -> None:
    op.execute("ALTER FUNCTION actions.tenants_with_schedules(timestamptz) OWNER TO actions_owner")
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("DROP FUNCTION actions.tenants_with_schedules(timestamptz)")
    op.execute("DROP POLICY schedules_job_lists_tenants ON actions.action_schedules")
    op.execute(f"REVOKE {GRANTED} FROM actions_job")
    op.execute("DROP INDEX actions.actions_by_schedule")
    op.execute(
        "ALTER TABLE actions.actions DROP CONSTRAINT actions_schedule_source,"
        " DROP CONSTRAINT actions_source_check,"
        " ADD CONSTRAINT actions_source_check"
        " CHECK (source IN ('audit', 'ad_hoc', 'automatic')),"
        " DROP COLUMN scheduled_for, DROP COLUMN schedule_id"
    )
    op.execute("DROP TABLE actions.schedule_runs")
    op.execute("DROP TABLE actions.action_schedules")
    op.execute("RESET ROLE")
