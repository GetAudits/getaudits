"""Question failed system notification (019 T2; FR-019-05; plan A6).

`question_failed`: when a question set to notify is answered with a failed answer, the people
and role members it names hear about it. An administrator can switch it like the other system
notifications, so the settings table must allow the key. Its deliveries are logged under the
feature `audits`, which the deliveries check already allows.

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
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
    "approval_waiting",
    "approval_decided",
    "ai_allowance",
)
AFTER = (*BEFORE, "question_failed")


def _check(keys: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{k}'" for k in keys)
    return (
        "ALTER TABLE notifications.system_settings"
        f" ADD CONSTRAINT system_settings_key_check CHECK (key IN ({listed}))"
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
    op.execute("DELETE FROM notifications.system_settings WHERE key = 'question_failed'")
    op.execute(
        "ALTER TABLE notifications.system_settings DROP CONSTRAINT system_settings_key_check"
    )
    op.execute(_check(BEFORE))
    op.execute("RESET ROLE")
