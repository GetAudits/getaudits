"""AI insights (feature 010 T12; FR-010-15; plan A14).

`copilot.insights` keeps a person's insights for one day and one set of filters, so opening the
tab again costs nothing. It is a cache, not a record: a person's earlier days are deleted when
they get new insights. The key includes the person, because the figures behind insights follow
each person's access (a deviation from A14's tenant-wide key, logged in tasks.md).

`copilot.insight_refreshes` counts Refresh presses per tenant and day (at most 5, A14).

The daily sweeper (T8) also removes earlier days' insights and counts: the tenant list function
gains the insights table, read through one more column grant to `copilot_job`.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["insights", "insight_refreshes"]
OLD_WORK = """
  SELECT c.tenant_id FROM copilot.conversations c
  WHERE c.updated_at < p_now - interval '90 days'
  UNION
  SELECT v.tenant_id FROM copilot.conversions v
  WHERE v.files_deleted_at IS NULL AND v.expires_at <= p_now
"""
NEW_WORK = """
  SELECT c.tenant_id FROM copilot.conversations c
  WHERE c.updated_at < p_now - interval '90 days'
  UNION
  SELECT v.tenant_id FROM copilot.conversions v
  WHERE v.files_deleted_at IS NULL AND v.expires_at <= p_now
  UNION
  SELECT i.tenant_id FROM copilot.insights i
  WHERE i.day < (p_now AT TIME ZONE 'UTC')::date
"""


def _replace_sweep_list(work: str) -> None:
    """The function belongs to `copilot_job` (0004), so only that role may replace it; it needs
    CREATE on the schema only for the moment of the change."""
    op.execute("GRANT CREATE ON SCHEMA copilot TO copilot_job")
    op.execute("SET LOCAL ROLE copilot_job")
    op.execute(
        "CREATE OR REPLACE FUNCTION copilot.tenants_with_sweep_work(p_now timestamptz)"
        " RETURNS SETOF text LANGUAGE sql STABLE SECURITY DEFINER"
        " SET search_path = pg_catalog, pg_temp"
        f" AS $$ {work} ORDER BY 1 $$"
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE CREATE ON SCHEMA copilot FROM copilot_job")


def upgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute(
        "CREATE TABLE copilot.insights ("
        " id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'),"
        " tenant_id text NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " user_id text NOT NULL,"
        " day date NOT NULL,"
        " filter_hash text NOT NULL CHECK (filter_hash ~ '^[0-9a-f]{64}$'),"
        " filters jsonb NOT NULL CHECK (jsonb_typeof(filters) = 'object'),"
        " observations jsonb NOT NULL CHECK (jsonb_typeof(observations) = 'array'),"
        " created_at timestamptz NOT NULL,"
        " UNIQUE (tenant_id, user_id, day, filter_hash))"
    )
    op.execute(
        "CREATE TABLE copilot.insight_refreshes ("
        " tenant_id text NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " day date NOT NULL,"
        " count integer NOT NULL CHECK (count >= 0),"
        " PRIMARY KEY (tenant_id, day))"
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE copilot.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE copilot.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON copilot.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON copilot.{table} TO copilot_app")
    # The sweeper's tenant list: only these columns, every tenant, read only.
    op.execute("GRANT SELECT (tenant_id, day) ON copilot.insights TO copilot_job")
    op.execute(
        "CREATE POLICY sweep_job_lists_tenants ON copilot.insights"
        " FOR SELECT TO copilot_job USING (true)"
    )
    op.execute("RESET ROLE")
    _replace_sweep_list(NEW_WORK)


def downgrade() -> None:
    _replace_sweep_list(OLD_WORK)
    op.execute("SET LOCAL ROLE copilot_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE copilot.{table}")
    op.execute("RESET ROLE")
