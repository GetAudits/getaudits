"""Index for public API incremental loads (feature 011 T6; FR-011-12; plan A11).

`GET /v1/audits?updatedSince=` reads a tenant's audits changed after a time; this index keeps
that read narrow.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute("CREATE INDEX audits_updated_at ON audits.audits (tenant_id, updated_at)")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute("DROP INDEX audits.audits_updated_at")
    op.execute("RESET ROLE")
