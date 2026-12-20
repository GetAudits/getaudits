"""Checklist tags on approvals (009; CodeAnt on #404).

A capsule limited by checklist tags reaches an approval whose audit's checklist carries one of
its tags, as audits does, so each approval keeps the tags `audit.submitted` names (none for
actions).

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE workflows_owner")
    op.execute(
        "ALTER TABLE workflows.approvals ADD COLUMN checklist_tag_ids text[] NOT NULL"
        " DEFAULT '{}' CHECK (cardinality(checklist_tag_ids) <= 200"
        " AND array_to_string(checklist_tag_ids, ',') ~ '^([0-9a-f]{32}(,[0-9a-f]{32})*)?$')"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE workflows_owner")
    op.execute("ALTER TABLE workflows.approvals DROP COLUMN checklist_tag_ids")
    op.execute("RESET ROLE")
