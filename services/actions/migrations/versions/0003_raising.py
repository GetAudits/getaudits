"""Raising actions (006 T7; FR-006-03, 05, 06; plan A8, A10).

- `due_at` may be empty: a configuration can turn the due date off (FR-006-23).
- `duplicate_of` links an action raised while an open one exists for the same audit question,
  when the configuration's duplicate rule says "raise and link".
- An automatic action always comes from an audit, as one raised by hand from an audit does.
- Indexes for the duplicate and repeat lookups.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("ALTER TABLE actions.actions ALTER COLUMN due_at DROP NOT NULL")
    op.execute(
        "ALTER TABLE actions.actions ADD COLUMN duplicate_of char(32)"
        " CHECK (duplicate_of ~ '^[0-9a-f]{32}$'),"
        " ADD CONSTRAINT actions_automatic_has_audit"
        " CHECK (source <> 'automatic' OR audit_id IS NOT NULL)"
    )
    op.execute(
        "CREATE INDEX actions_question ON actions.actions"
        " (tenant_id, checklist_id, question_id, location_id, raised_at DESC)"
        " WHERE question_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX actions_audit_question ON actions.actions (tenant_id, audit_id, question_id)"
        " WHERE audit_id IS NOT NULL"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("DROP INDEX actions.actions_audit_question")
    op.execute("DROP INDEX actions.actions_question")
    op.execute(
        "ALTER TABLE actions.actions DROP CONSTRAINT actions_automatic_has_audit,"
        " DROP COLUMN duplicate_of"
    )
    # Refused while any action has no due date: a downgrade must not invent one.
    op.execute("ALTER TABLE actions.actions ALTER COLUMN due_at SET NOT NULL")
    op.execute("RESET ROLE")
