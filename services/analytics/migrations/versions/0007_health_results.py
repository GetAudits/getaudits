"""Configuration health results (009 T12; FR-009-17; plan A9).

One row per tenant and check with its last result: status, how many gaps it found, the first
50 of them with a link to fix each, and when and by whom it ran. A new run updates the row;
rows are never deleted.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "CREATE TABLE analytics.health_results ("
        " tenant_id char(32) NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " check_key text NOT NULL CHECK (check_key ~ '^[a-z_]{1,64}$'),"
        " status text NOT NULL CHECK (status IN ('ok', 'attention', 'unavailable')),"
        " found integer NOT NULL DEFAULT 0 CHECK (found >= 0),"
        " items jsonb NOT NULL DEFAULT '[]'"
        " CHECK (jsonb_typeof(items) = 'array' AND jsonb_array_length(items) <= 50),"
        " message text CHECK (length(message) <= 500),"
        " ran_at timestamptz NOT NULL,"
        " ran_by char(32) CHECK (ran_by ~ '^[0-9a-f]{32}$'),"
        " ran_by_name text CHECK (length(ran_by_name) <= 200),"
        " PRIMARY KEY (tenant_id, check_key))"
    )
    op.execute("ALTER TABLE analytics.health_results ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytics.health_results FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytics.health_results "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON analytics.health_results TO analytics_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("DROP TABLE analytics.health_results")
    op.execute("RESET ROLE")
