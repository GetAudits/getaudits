"""Approval state on audits (009 T4; FR-009-04, 06; plan A3).

`approval_status` is none until an approval workflow holds the audit: pending while it waits,
then approved, or rejected (the audit is reopened with the reason). `approval_id` is the
workflows service's approval it follows, so a late event of an older approval changes nothing.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute(
        "ALTER TABLE audits.audits"
        " ADD COLUMN approval_status text NOT NULL DEFAULT 'none'"
        " CHECK (approval_status IN ('none', 'pending', 'approved', 'rejected')),"
        " ADD COLUMN approval_id char(32) CHECK (approval_id ~ '^[0-9a-f]{32}$')"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute("ALTER TABLE audits.audits DROP COLUMN approval_id, DROP COLUMN approval_status")
    op.execute("RESET ROLE")
