"""A second step at sign-in (feature 031 T3; FR-031-07 to 13; plan Data).

`users.second_step_at` is when the person's authenticator app was set up; empty when it is off. The
key itself stays with the sign-in service. `governance_settings.second_step_rule` says who must
have one.

Revision ID: 0025
Revises: 0024
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("ALTER TABLE platform.users ADD COLUMN second_step_at timestamptz")
    op.execute(
        "ALTER TABLE platform.governance_settings"
        " ADD COLUMN second_step_rule text NOT NULL DEFAULT 'nobody'"
        " CHECK (second_step_rule IN ('nobody', 'admins', 'everyone'))"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("ALTER TABLE platform.governance_settings DROP COLUMN second_step_rule")
    op.execute("ALTER TABLE platform.users DROP COLUMN second_step_at")
    op.execute("RESET ROLE")
