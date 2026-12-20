"""Manual reminders (007 T4; plan A14).

`last_reminded_at` holds when someone last sent a manual reminder for the action, so a second
reminder within the hour is refused.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("ALTER TABLE actions.actions ADD COLUMN last_reminded_at timestamptz")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("ALTER TABLE actions.actions DROP COLUMN last_reminded_at")
    op.execute("RESET ROLE")
