"""Who created and last changed each configuration and assignee rule, when a configuration was
last used, and at most one active default assignee rule per tenant (006 T6; FR-006-23, 24).

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
AUTHORS = (
    "ADD COLUMN created_by {created_by}, ADD COLUMN created_by_name text,"
    " ADD COLUMN updated_by {updated_by}, ADD COLUMN updated_by_name text"
).format(created_by=OPT_ID.format(col="created_by"), updated_by=OPT_ID.format(col="updated_by"))


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(f"ALTER TABLE actions.configurations {AUTHORS}, ADD COLUMN last_used_at timestamptz")
    op.execute(f"ALTER TABLE actions.assignee_rules {AUTHORS}")
    op.execute(
        "CREATE UNIQUE INDEX assignee_rules_one_default ON actions.assignee_rules (tenant_id)"
        " WHERE is_default AND status = 1"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("DROP INDEX actions.assignee_rules_one_default")
    op.execute(
        "ALTER TABLE actions.assignee_rules DROP COLUMN created_by, DROP COLUMN created_by_name,"
        " DROP COLUMN updated_by, DROP COLUMN updated_by_name"
    )
    op.execute(
        "ALTER TABLE actions.configurations DROP COLUMN created_by, DROP COLUMN created_by_name,"
        " DROP COLUMN updated_by, DROP COLUMN updated_by_name, DROP COLUMN last_used_at"
    )
    op.execute("RESET ROLE")
