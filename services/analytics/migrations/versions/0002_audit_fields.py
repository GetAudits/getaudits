"""Custom field answers of submitted audits, for the custom field filter (007 T9; FR-007-01;
plan A6 as changed in T6).

Custom fields are answered on the audit's start screen (005 FR-005-04, setup answers), not stored
on locations, so analytics copies each answered value with its audit. One row per value: a
multiple choice answer has a row per chosen option. Rows go with their audit (plan A8).

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "CREATE TABLE analytics.audit_fields ("
        " tenant_id char(32) NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " audit_id char(32) NOT NULL CHECK (audit_id ~ '^[0-9a-f]{32}$'),"
        " field_id char(32) NOT NULL CHECK (field_id ~ '^[0-9a-f]{32}$'),"
        " field_name text NOT NULL CHECK (btrim(field_name) <> '' AND length(field_name) <= 200),"
        " value_text text NOT NULL CHECK (btrim(value_text) <> '' AND length(value_text) <= 500),"
        " PRIMARY KEY (tenant_id, audit_id, field_id, value_text),"
        " FOREIGN KEY (tenant_id, audit_id) REFERENCES analytics.audit_facts (tenant_id, audit_id)"
        " ON DELETE CASCADE)"
    )
    op.execute(
        "CREATE INDEX audit_fields_value ON analytics.audit_fields"
        " (tenant_id, field_id, lower(value_text))"
    )
    op.execute("ALTER TABLE analytics.audit_fields ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytics.audit_fields FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytics.audit_fields "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON analytics.audit_fields TO analytics_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("DROP TABLE analytics.audit_fields")
    op.execute("RESET ROLE")
