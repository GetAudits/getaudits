"""Drop the 0003 index (feature 011; CodeAnt on #400; plan A11).

`audits_updated` from 0001, on `(tenant_id, updated_at DESC)`, already serves
`GET /v1/audits?updatedSince=`: a btree index is read in either direction. The 0003 copy only
added work to every audit write.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute("DROP INDEX audits.audits_updated_at")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute("CREATE INDEX audits_updated_at ON audits.audits (tenant_id, updated_at)")
    op.execute("RESET ROLE")
