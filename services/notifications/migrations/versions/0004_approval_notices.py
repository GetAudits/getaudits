"""Approval system notifications (009 T4; FR-009-07; plan A2).

Two system notifications an administrator can switch: `approval_waiting` (an approval level
waits for its approvers, and once more when it is overdue) and `approval_decided` (the submitter
hears the outcome).

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

BEFORE = (
    "action_assigned",
    "action_due_soon",
    "action_overdue",
    "action_submitted",
    "action_rejected",
    "action_closed",
    "extension_requested",
    "extension_decided",
    "schedule_missed",
    "schedule_skipped",
    "audit_submitted",
)
AFTER = (*BEFORE, "approval_waiting", "approval_decided")


DROP = "ALTER TABLE notifications.system_settings DROP CONSTRAINT system_settings_key_check"


def _check(keys: tuple[str, ...], *, valid: bool = True) -> str:
    listed = ", ".join(f"'{k}'" for k in keys)
    return (
        "ALTER TABLE notifications.system_settings"
        f" ADD CONSTRAINT system_settings_key_check CHECK (key IN ({listed}))"
        + ("" if valid else " NOT VALID")
    )


def upgrade() -> None:
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(
        "ALTER TABLE notifications.system_settings DROP CONSTRAINT system_settings_key_check"
    )
    op.execute(_check(AFTER))
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(
        "DELETE FROM notifications.system_settings"
        " WHERE key IN ('approval_waiting', 'approval_decided')"
    )
    op.execute(
        "ALTER TABLE notifications.system_settings DROP CONSTRAINT system_settings_key_check"
    )
    op.execute(_check(BEFORE))
    op.execute("RESET ROLE")
