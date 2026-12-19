"""Schedules actions from the platform's access grant (ADR-005; 004 plan A5, A7, A8).

The grant carries, per usable capsule, the actions on `feat:schedules`, the companies and
locations it covers and the checklists it reaches. Capsules combine as a union; an empty
dimension means no restriction (002 plan A6).
"""

FEATURE = "feat:schedules"
VIEW, CREATE, EDIT, ARCHIVE = (
    f"schedule:portal:{v}" for v in ("view", "create", "edit", "archive")
)
# Extra capabilities on the row (004 plan A5).
SKIP, LOCK, REASSIGN, OTHERS = (
    f"schedule:portal:{v}" for v in ("skip", "lock", "reassign", "others")
)
ALL_ACTIONS = (VIEW, CREATE, EDIT, ARCHIVE, SKIP, LOCK, REASSIGN, OTHERS)
