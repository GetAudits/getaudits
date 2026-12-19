"""Outbox and inbox for events between services (feature 005 T2; 005 plan A2).

Forms sends `checklist.changed` to the audits service through `forms.outbox`. The relay reads
pending rows through two functions owned by the no-login role `forms_relay`; `forms_app` may only
execute them (see `getaudits_shared.outbox`).

Revision ID: 0002
Revises: 0001
"""

from alembic import op
from getaudits_shared import outbox

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in outbox.upgrade_sql("forms", "forms_owner", "forms_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("forms", "forms_owner", "forms_app"):
        op.execute(statement)
