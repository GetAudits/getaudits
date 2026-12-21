"""Governance settings (feature 009 T14; FR-009-18, 20; plan A10).

One row per tenant; a tenant without a row uses the defaults below, and Reset to defaults writes
them back. Location capture at the start and at the completion of an audit is off, optional or
required; camera photos may be stamped with date, time and location; gallery photos may keep
their own date, time and location; the minimum location accuracy is standard (100 m) or strict
(25 m); dates show in one of four formats. Rows are updated, never deleted (Article 4).

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
CAPTURE = "text NOT NULL DEFAULT 'off' CHECK ({col} IN ('off', 'optional', 'required'))"
DATE_FORMATS = "'D MMM YYYY', 'DD/MM/YYYY', 'MM/DD/YYYY', 'YYYY-MM-DD'"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.governance_settings ("
        " tenant_id char(32) PRIMARY KEY CHECK (tenant_id ~ '^[0-9a-f]{32}$')"
        " REFERENCES platform.tenants (id),"
        f" capture_at_start {CAPTURE.format(col='capture_at_start')},"
        f" capture_at_completion {CAPTURE.format(col='capture_at_completion')},"
        " stamp_photos boolean NOT NULL DEFAULT false,"
        " gallery_photo_details boolean NOT NULL DEFAULT false,"
        " accuracy text NOT NULL DEFAULT 'standard' CHECK (accuracy IN ('standard', 'strict')),"
        " date_format text NOT NULL DEFAULT 'D MMM YYYY'"
        f" CHECK (date_format IN ({DATE_FORMATS})),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " updated_by char(32) CHECK (updated_by ~ '^[0-9a-f]{32}$'),"
        " FOREIGN KEY (tenant_id, updated_by) REFERENCES platform.users (tenant_id, id))"
    )
    op.execute("ALTER TABLE platform.governance_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.governance_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.governance_settings "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.governance_settings TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TABLE platform.governance_settings")
    op.execute("RESET ROLE")
