"""Audit trail feed (feature 009 T16; FR-009-21; AC-009-07; plan A11).

Every row added to `reports.activity_log` also adds an `activity.recorded` event to
`reports.outbox` in the same transaction (a trigger, `getaudits_shared.trail`), so the
platform's audit trail gets each change once. The rows already logged are sent once by this
migration.

Revision ID: 0003
Revises: 0002
"""

from alembic import op
from getaudits_shared import trail

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE reports_owner")
    for statement in trail.source_upgrade_sql("reports"):
        op.execute(statement)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE reports_owner")
    for statement in trail.source_downgrade_sql("reports"):
        op.execute(statement)
    op.execute("RESET ROLE")
