"""The tenant's AI switch as copilot last reported it (feature 010 T9; FR-010-01, 02).

Copilot owns the switch; each change arrives as `ai.setting_changed` and is kept here, latest
first by the time it was made, so `/me` can leave the Copilot menu item and the AI entry points
out while AI is off. AI counts as on only while the accepted notice is the current one
(`getaudits_shared.ai`). Rows are updated, never deleted (Article 4).

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.ai_switch ("
        " tenant_id char(32) PRIMARY KEY CHECK (tenant_id ~ '^[0-9a-f]{32}$')"
        " REFERENCES platform.tenants (id),"
        " enabled boolean NOT NULL,"
        " notice_version text CHECK (length(notice_version) BETWEEN 1 AND 20),"
        " changed_at timestamptz NOT NULL,"
        " CHECK (NOT enabled OR notice_version IS NOT NULL))"
    )
    op.execute("ALTER TABLE platform.ai_switch ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.ai_switch FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.ai_switch "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.ai_switch TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TABLE platform.ai_switch")
    op.execute("RESET ROLE")
