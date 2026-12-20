"""Analytics activity log: who exported what, and later who changed analytics settings (007 T13;
FR-007-23; constitution Article 5). Append only for the app role.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} IS NULL OR {col} ~ '^[0-9a-f]{{32}}$')"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "CREATE TABLE analytics.activity_log ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')},"
        f" user_id {OPT_ID.format(col='user_id')},"
        " user_name text,"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON analytics.activity_log (tenant_id, entity_type, entity_id)"
    )
    op.execute("ALTER TABLE analytics.activity_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytics.activity_log FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytics.activity_log "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT ON analytics.activity_log TO analytics_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("DROP TABLE analytics.activity_log")
    op.execute("RESET ROLE")
