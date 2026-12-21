"""Audit trail feed (feature 009 T16; FR-009-21; AC-009-07; plan A11).

Every row added to `schedules.activity_log` also adds an `activity.recorded` event to
`schedules.outbox` in the same transaction (a trigger, `getaudits_shared.trail`), so the
platform's audit trail gets each change once. The rows already logged are sent once by this
migration.

Revision ID: 0008
Revises: 0007
"""

from alembic import op
from getaudits_shared import trail

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    for statement in trail.source_upgrade_sql("schedules"):
        op.execute(statement)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    for statement in trail.source_downgrade_sql("schedules"):
        op.execute(statement)
    op.execute("RESET ROLE")
