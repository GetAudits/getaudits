"""Who made each change, by name, in the schedules activity log (feature 004 T12).

The log is append-only and other services keep user names, so each new row keeps the actor's
name as it was when they acted. Rows written before this have none.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("ALTER TABLE schedules.activity_log ADD COLUMN user_name text")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("ALTER TABLE schedules.activity_log DROP COLUMN user_name")
    op.execute("RESET ROLE")
