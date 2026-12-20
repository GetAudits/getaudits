"""Deliveries keep the recipient's name for the delivery log; rules and custom notifications
get a version for safe editing (006 T24; FR-006-31, 35, 37).

An in-app delivery's `recipient` is the user id, so two people with the same name are still told
apart by the once-per-event index (BR-006-07); an email delivery's is the address. The name is
what the delivery log shows next to it. An edit names the version it read, so a second editor
cannot overwrite the first without seeing it (409 `version_conflict`).

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(
        "ALTER TABLE notifications.deliveries ADD COLUMN recipient_name text"
        " CHECK (length(recipient_name) <= 200)"
    )
    for table in ("distribution_rules", "custom_notifications"):
        op.execute(
            f"ALTER TABLE notifications.{table}"
            " ADD COLUMN version integer NOT NULL DEFAULT 1 CHECK (version >= 1)"
        )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE notifications_owner")
    for table in ("distribution_rules", "custom_notifications"):
        op.execute(f"ALTER TABLE notifications.{table} DROP COLUMN version")
    op.execute("ALTER TABLE notifications.deliveries DROP COLUMN recipient_name")
    op.execute("RESET ROLE")
