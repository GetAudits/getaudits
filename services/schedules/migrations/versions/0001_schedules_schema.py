"""Schedules schema: roles, schedules, occurrences, activity log (feature 004 T4).

Tenants, companies, locations, users and checklists live in other services, so their ids here
are checked 32-character ids without a database link (ADR-002). Names are copied at save time so
lists never call another service. Every table forces row-level security on `app.tenant_id`.
`schedules_app` may delete occurrences only: never-started, unedited future occurrences are
replaced when a series is edited (plan A9); everything else is archived (constitution Article 4).

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
STAMPS = (
    "created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()"
)
SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["schedules", "occurrences", "activity_log"]
GRANTS = {
    "schedules": "SELECT, INSERT, UPDATE",
    "occurrences": "SELECT, INSERT, UPDATE, DELETE",
    "activity_log": "SELECT, INSERT",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'schedules_owner') THEN
            CREATE ROLE schedules_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'schedules_app') THEN
            CREATE ROLE schedules_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE schedules_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE schedules_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'schedules_owner', 'MEMBER') THEN
            EXECUTE format('GRANT schedules_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA schedules TO schedules_owner")
    op.execute("REVOKE ALL ON SCHEMA schedules FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA schedules TO schedules_app")
    op.execute("SET LOCAL ROLE schedules_owner")

    op.execute(
        "CREATE TABLE schedules.schedules ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" company_id {_id('company_id')},"
        " company_name text NOT NULL,"
        " title text NOT NULL CHECK (btrim(title) <> '' AND length(title) <= 200),"
        " title_edited boolean NOT NULL DEFAULT false,"
        " category text NOT NULL DEFAULT '' CHECK (length(category) <= 100),"
        " description text NOT NULL DEFAULT '' CHECK (length(description) <= 2000),"
        " location_picks jsonb NOT NULL DEFAULT '{}',"
        " checklist_picks jsonb NOT NULL DEFAULT '{}',"
        " assignee_picks jsonb NOT NULL DEFAULT '{}',"
        " assignee_mode text NOT NULL CHECK (assignee_mode IN ('any', 'each')),"
        " responsible_only boolean NOT NULL DEFAULT false,"
        " rule jsonb NOT NULL,"
        " start_time time NOT NULL,"
        " duration_minutes integer NOT NULL CHECK (duration_minutes BETWEEN 15 AND 10080),"
        " due_soon_minutes integer NOT NULL DEFAULT 1440 CHECK (due_soon_minutes >= 0),"
        " remind_before_start_minutes integer[] NOT NULL DEFAULT '{}',"
        " remind_before_end_minutes integer[] NOT NULL DEFAULT '{}',"
        " lock_default boolean NOT NULL DEFAULT false,"
        " late_minutes integer NOT NULL DEFAULT 0 CHECK (late_minutes >= 0),"
        " resolved jsonb NOT NULL DEFAULT '{}',"
        # Copies of the resolved ids, for scope and own-only filters in SQL (plan A7, A8).
        " location_ids text[] NOT NULL DEFAULT '{}',"
        " checklist_ids text[] NOT NULL DEFAULT '{}',"
        " assignee_ids text[] NOT NULL DEFAULT '{}',"
        " horizon_until date,"
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        f" created_by {_id('created_by')}, created_by_name text NOT NULL,"
        f" updated_by {_id('updated_by')}, {STAMPS},"
        " UNIQUE (tenant_id, id))"
    )
    op.execute("CREATE INDEX schedules_list ON schedules.schedules (tenant_id, status, company_id)")
    op.execute("CREATE INDEX schedules_assignees ON schedules.schedules USING gin (assignee_ids)")
    op.execute(
        "CREATE INDEX schedules_horizon ON schedules.schedules (horizon_until) WHERE status = 1"
    )

    op.execute(
        "CREATE TABLE schedules.occurrences ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " schedule_id char(32) NOT NULL,"
        f" location_id {_id('location_id')},"
        " location_name text NOT NULL,"
        " time_zone text NOT NULL,"
        f" company_id {_id('company_id')},"
        " company_name text NOT NULL,"
        f" checklist_id {_id('checklist_id')},"
        " checklist_name text NOT NULL,"
        " assignee_ids text[] NOT NULL DEFAULT '{}',"
        # '' for mode any (one row any assignee may start); the assignee id for mode each.
        " assignee_key text NOT NULL DEFAULT '',"
        " mode text NOT NULL CHECK (mode IN ('any', 'each')),"
        # The local date the rule made this occurrence for. It never changes, so an occurrence
        # edited on its own keeps its place and the series never adds a second one that day.
        " slot_date date NOT NULL,"
        " starts_at timestamptz NOT NULL,"
        " ends_at timestamptz NOT NULL,"
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2, 3, 4)),"
        " skip_reason text CHECK (length(skip_reason) <= 500),"
        f" skipped_by {_opt('skipped_by')},"
        " skipped_by_name text,"
        " skipped_at timestamptz,"
        " locked boolean NOT NULL DEFAULT false,"
        " edited boolean NOT NULL DEFAULT false,"
        f" audit_id {_opt('audit_id')},"
        f" started_by {_opt('started_by')},"
        " started_by_name text,"
        " started_at timestamptz,"
        " completed_at timestamptz,"
        " archived boolean NOT NULL DEFAULT false,"
        f" {STAMPS},"
        " CHECK (ends_at > starts_at),"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, schedule_id) REFERENCES schedules.schedules (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX occurrences_slot ON schedules.occurrences"
        " (tenant_id, schedule_id, location_id, checklist_id, assignee_key, slot_date)"
    )
    op.execute("CREATE INDEX occurrences_starts ON schedules.occurrences (tenant_id, starts_at)")
    op.execute(
        "CREATE INDEX occurrences_assignees ON schedules.occurrences USING gin (assignee_ids)"
    )
    op.execute(
        "CREATE INDEX occurrences_schedule ON schedules.occurrences"
        " (tenant_id, schedule_id, status)"
    )

    op.execute(
        "CREATE TABLE schedules.activity_log ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_opt('user_id')},"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON schedules.activity_log (tenant_id, entity_type, entity_id)"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE schedules.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE schedules.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON schedules.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON schedules.{table} TO schedules_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    for table in ["activity_log", "occurrences", "schedules"]:
        op.execute(f"DROP TABLE schedules.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA schedules FROM schedules_app, schedules_owner")
