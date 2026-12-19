"""Names of people assigned to one occurrence (feature 004 T8).

Reassigning or editing one occurrence may name people who are not among the schedule's resolved
assignees, so the occurrence keeps their names itself (id to name). Empty means "use the
schedule's names".

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute(
        "ALTER TABLE schedules.occurrences"
        " ADD COLUMN assignee_names jsonb NOT NULL DEFAULT '{}'::jsonb"
        " CHECK (jsonb_typeof(assignee_names) = 'object')"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("ALTER TABLE schedules.occurrences DROP COLUMN assignee_names")
    op.execute("RESET ROLE")
