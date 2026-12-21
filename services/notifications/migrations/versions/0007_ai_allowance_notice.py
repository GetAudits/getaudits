"""AI allowance system notification (010 T3; FR-010-04; plan A9).

`ai_allowance`: the administrator who turned AI on hears once a month that 80 percent of the
organisation's AI allowance is used. An administrator can switch it like the other system
notifications. Its deliveries are logged under the feature `copilot`.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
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
)
AFTER = (*BEFORE, "ai_allowance")
FEATURES = "'audits', 'actions', 'schedules', 'reports', 'webhooks'"


def _delivery_features(listed: str, *, valid: bool = True) -> None:
    op.execute("ALTER TABLE notifications.deliveries DROP CONSTRAINT deliveries_feature_check")
    op.execute(
        "ALTER TABLE notifications.deliveries ADD CONSTRAINT deliveries_feature_check"
        f" CHECK (feature IN ({listed}))" + ("" if valid else " NOT VALID")
    )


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
    _delivery_features(f"{FEATURES}, 'copilot'")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute("DELETE FROM notifications.system_settings WHERE key = 'ai_allowance'")
    # Logged AI deliveries are kept (Article 4); the narrower check applies to new rows only.
    _delivery_features(FEATURES, valid=False)
    op.execute(
        "ALTER TABLE notifications.system_settings DROP CONSTRAINT system_settings_key_check"
    )
    op.execute(_check(BEFORE))
    op.execute("RESET ROLE")
