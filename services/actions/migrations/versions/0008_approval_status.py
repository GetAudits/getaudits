"""Approval state on actions (009 T4; FR-009-04, 06; plan A3).

`approval_status` is none until an approval workflow holds a submitted action: pending while it
waits (its reviewer cannot close or reject it), then approved (the reviewer closes it as usual),
or rejected (it returns to its assignees with the approver's comment). `approval_id` is the
workflows service's approval it follows, so a late event of an older approval changes nothing.

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(
        "ALTER TABLE actions.actions"
        " ADD COLUMN approval_status text NOT NULL DEFAULT 'none'"
        " CHECK (approval_status IN ('none', 'pending', 'approved', 'rejected')),"
        " ADD COLUMN approval_id char(32) CHECK (approval_id ~ '^[0-9a-f]{32}$')"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("ALTER TABLE actions.actions DROP COLUMN approval_id, DROP COLUMN approval_status")
    op.execute("RESET ROLE")
