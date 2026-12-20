"""Approval states of audits (009 T4; FR-009-04; plan A3).

One row per audit an approval workflow held, from `approval.started` and `approval.decided`:
while it is pending the audit stays out of every score, and counts in volume figures only when
the tenant counts audits in progress. Kept apart from the audit facts so the order the events
arrive in does not matter.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "CREATE TABLE analytics.approval_states ("
        " tenant_id char(32) NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " audit_id char(32) NOT NULL CHECK (audit_id ~ '^[0-9a-f]{32}$'),"
        " approval_id char(32) NOT NULL CHECK (approval_id ~ '^[0-9a-f]{32}$'),"
        " status text NOT NULL"
        " CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled')),"
        " changed_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, audit_id))"
    )
    op.execute(
        "CREATE INDEX approval_states_pending ON analytics.approval_states (tenant_id, audit_id)"
        " WHERE status = 'pending'"
    )
    op.execute("ALTER TABLE analytics.approval_states ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytics.approval_states FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON analytics.approval_states "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON analytics.approval_states TO analytics_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("DROP TABLE analytics.approval_states")
    op.execute("RESET ROLE")
