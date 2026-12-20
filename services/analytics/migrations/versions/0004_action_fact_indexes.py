"""Indexes for public action reporting (feature 011 T7; CodeAnt on #401; plan A11).

`GET /v1/reporting/actions` pages newest raised first by `(raised_at, action_id)` and filters
`updatedSince` on `changed_at`; without these a large tenant's read scans its action facts.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "CREATE INDEX action_facts_raised"
        " ON analytics.action_facts (tenant_id, raised_at DESC, action_id DESC)"
    )
    op.execute(
        "CREATE INDEX action_facts_changed ON analytics.action_facts (tenant_id, changed_at)"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("DROP INDEX analytics.action_facts_changed")
    op.execute("DROP INDEX analytics.action_facts_raised")
    op.execute("RESET ROLE")
