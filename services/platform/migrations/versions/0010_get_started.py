"""Tenant industry and get started state (feature 008 T4; FR-008-02, 04; plan A7).

The industry is one of the shared industry ids (the same list the template library uses), kept
as text with a format check so adding an industry needs no migration. Done is set once, by the
get started page or by forms when the tenant's first checklist is published or a template is
used. `platform_app` may update only these three columns of its own tenant row.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "ALTER TABLE platform.tenants"
        " ADD COLUMN industry text CHECK (industry ~ '^[a-z][a-z-]{1,39}$'),"
        " ADD COLUMN get_started_done_at timestamptz,"
        " ADD COLUMN get_started_done_by char(32)"
        " CHECK (get_started_done_by ~ '^[0-9a-f]{32}$'),"
        " ADD CONSTRAINT tenants_get_started_done_by_needs_at"
        " CHECK (get_started_done_by IS NULL OR get_started_done_at IS NOT NULL)"
    )
    op.execute(
        "GRANT UPDATE (industry, get_started_done_at, get_started_done_by, updated_at)"
        " ON platform.tenants TO platform_app"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "REVOKE UPDATE (industry, get_started_done_at, get_started_done_by, updated_at)"
        " ON platform.tenants FROM platform_app"
    )
    op.execute(
        "ALTER TABLE platform.tenants DROP CONSTRAINT tenants_get_started_done_by_needs_at,"
        " DROP COLUMN get_started_done_by, DROP COLUMN get_started_done_at, DROP COLUMN industry"
    )
    op.execute("RESET ROLE")
