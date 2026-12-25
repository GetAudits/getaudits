"""Minutes without activity before a person is signed out, per tenant (15 unless changed).

Saved with the other sign-in settings by the Owner; the host applies it in the browser.

Revision ID: 0019
Revises: 0018
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "ALTER TABLE platform.governance_settings"
        " ADD COLUMN session_idle_minutes smallint NOT NULL DEFAULT 15"
        " CHECK (session_idle_minutes IN (5, 15, 30, 60, 240, 480))"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("ALTER TABLE platform.governance_settings DROP COLUMN session_idle_minutes")
    op.execute("RESET ROLE")
