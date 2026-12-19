"""Outbox and inbox for events between services (feature 005 T3; 005 plan A2, A4, A12).

The schedules service consumes `audit.started`, `audit.submitted` and `audit.reopened` through
`schedules.inbox`, and sends `occurrence.link_refused` through `schedules.outbox`. The relay reads
pending rows through functions owned by the no-login role `schedules_relay`.

Revision ID: 0005
Revises: 0004
"""

from alembic import op
from getaudits_shared import outbox

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in outbox.upgrade_sql("schedules", "schedules_owner", "schedules_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("schedules", "schedules_owner", "schedules_app"):
        op.execute(statement)
