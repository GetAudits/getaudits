"""Public API v1 (feature 011 T9; FR-011-22; plan A7).

`idempotency_records`: the first answer to a public schedule create, kept 24 hours.

Revision ID: 0007
Revises: 0006
"""

from alembic import op
from getaudits_shared.public_api import idempotency_table_sql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute(idempotency_table_sql("schedules"))
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON schedules.idempotency_records TO schedules_app"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("DROP TABLE schedules.idempotency_records")
    op.execute("RESET ROLE")
