"""Working and closing actions (006 T8; FR-006-09, 10; BR-006-03).

Who submitted an action, so nobody reviews their own submission, and their name for the
screens and emails.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(
        "ALTER TABLE actions.actions ADD COLUMN submitted_by char(32)"
        " CHECK (submitted_by ~ '^[0-9a-f]{32}$'),"
        " ADD COLUMN submitted_by_email text CHECK (length(submitted_by_email) <= 254),"
        " ADD COLUMN submitted_by_name text CHECK (length(submitted_by_name) <= 200)"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(
        "ALTER TABLE actions.actions DROP COLUMN submitted_by_name,"
        " DROP COLUMN submitted_by_email, DROP COLUMN submitted_by"
    )
    op.execute("RESET ROLE")
