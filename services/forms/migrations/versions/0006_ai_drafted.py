"""AI draft flag on checklists (feature 010 T5; FR-010-07; plan A11).

A checklist created from a Copilot draft is labelled "AI draft" until a person saves an edit to
its content or publishes it. Existing checklists were all made by people, so they start false.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE forms_owner")
    op.execute("ALTER TABLE forms.checklists ADD COLUMN ai_drafted boolean NOT NULL DEFAULT false")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE forms_owner")
    op.execute("ALTER TABLE forms.checklists DROP COLUMN ai_drafted")
    op.execute("RESET ROLE")
