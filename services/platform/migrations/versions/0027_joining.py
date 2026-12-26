"""Joining by invitation (feature 033 T1; FR-033-02; AC-033-03; plan Data).

`users.invitation_id` is the invitation a person joined by. It is unique in a tenant, so the
joining service can repeat its request and get the person it already made.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "ALTER TABLE platform.users ADD COLUMN invitation_id char(32)"
        " CHECK (invitation_id ~ '^[0-9a-f]{32}$')"
    )
    op.execute(
        "CREATE UNIQUE INDEX users_by_invitation ON platform.users (tenant_id, invitation_id)"
        " WHERE invitation_id IS NOT NULL"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP INDEX platform.users_by_invitation")
    op.execute("ALTER TABLE platform.users DROP COLUMN invitation_id")
    op.execute("RESET ROLE")
