"""Feature access catalogue (feature 002; FR-002-23, FR-002-24; plan A3, A4, A5; research R1).

One row per Feature access row. A row's level is a named bundle of actions:

    off   none
    read  view
    edit  view, create, edit
    full  view, create, edit, archive

There is no delete (constitution Article 4, spec decision Q2). The licence tier caps each row
(`ceiling`). Rows for modules not built yet are listed as coming soon and cannot be granted;
each module turns its rows on when it ships. Feature keys are the recorded names (plan A4);
companies keep `feat:companies` from 001.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

LEVELS: tuple[str, ...] = ("off", "read", "edit", "full")
LEVEL_VERBS: dict[str, tuple[str, ...]] = {
    "off": (),
    "read": ("view",),
    "edit": ("view", "create", "edit"),
    "full": ("view", "create", "edit", "archive"),
}
TIERS = ("FULL", "LITE", "GUEST")
CONFIG_CEILING = {"FULL": "full", "LITE": "off", "GUEST": "off"}


@dataclass(frozen=True)
class Row:
    feature: str
    entity: str
    label: str
    group: str
    ceiling: Mapping[str, str] = field(default_factory=lambda: dict(CONFIG_CEILING))
    coming_soon: bool = False


def actions_for(row: Row, level: str) -> frozenset[str]:
    return frozenset(f"{row.entity}:portal:{verb}" for verb in LEVEL_VERBS[level])


CONFIGURATION_ROWS: tuple[Row, ...] = (
    Row("feat:companies", "company", "Companies", "configuration"),
    Row("feat:locations", "location", "Locations", "configuration"),
    Row("feat:departments", "department", "Departments", "configuration"),
    Row("feat:tags", "tag", "Tags and categories", "configuration"),
    Row("feat:associations", "association", "Associations", "configuration"),
    Row("feat:hierarchy_nodes", "hierarchy_node", "Hierarchy", "configuration"),
    Row("feat:custom_fields", "custom_field", "Custom fields", "configuration"),
    Row("feat:users", "user", "Users", "configuration"),
    Row("feat:roles", "role", "Roles", "configuration"),
    Row("feat:policies", "policy", "Permissions", "configuration"),
)


def _soon(feature: str, entity: str, label: str, group: str, lite: str, guest: str) -> Row:
    return Row(
        feature,
        entity,
        label,
        group,
        ceiling={"FULL": "full", "LITE": lite, "GUEST": guest},
        coming_soon=True,
    )


# Rows of modules that have shipped (feature 003 plan A9: building checklists is for Full users;
# Lite and Guest read them so they can run audits).
MODULE_ROWS: tuple[Row, ...] = (
    Row(
        "feat:checklists",
        "checklist",
        "Checklists",
        "audits",
        ceiling={"FULL": "full", "LITE": "read", "GUEST": "read"},
    ),
)

# Ceilings from the "Learn about licence tiers" prose; rows not recorded are off for Lite and
# Guest (plan A3). Each module confirms its own rows when it ships.
COMING_SOON_ROWS: tuple[Row, ...] = (
    _soon("feat:audit_types", "audit_type", "Audit types", "audits", "off", "off"),
    _soon(
        "feat:message_templates", "message_template", "Message templates", "audits", "off", "off"
    ),
    _soon(
        "feat:distribution_list", "distribution_list", "Distribution list", "audits", "off", "off"
    ),
    _soon("feat:report_styles", "report_style", "Report styles", "reports", "edit", "read"),
    _soon("feat:reports", "report", "Reports", "reports", "edit", "read"),
    _soon("feat:dashboards", "dashboard", "Dashboards", "reports", "off", "off"),
    _soon("feat:tasks", "task", "Tasks and actions", "tasks", "edit", "read"),
    _soon("feat:action_settings", "action_setting", "Action settings", "tasks", "off", "off"),
    _soon("feat:schedules", "schedule", "Schedules", "schedules", "off", "off"),
    _soon("feat:settings", "setting", "Settings", "configuration", "off", "off"),
)

CATALOGUE: tuple[Row, ...] = CONFIGURATION_ROWS + MODULE_ROWS + COMING_SOON_ROWS
BY_FEATURE: dict[str, Row] = {row.feature: row for row in CATALOGUE}


def full_grants() -> dict[str, tuple[str, ...]]:
    """Every shipped row at full: the system FULL policy (Admin and Owner)."""
    rows = CONFIGURATION_ROWS + MODULE_ROWS
    return {row.feature: tuple(sorted(actions_for(row, "full"))) for row in rows}


def ceiling_grants(tier: str) -> dict[str, tuple[str, ...]]:
    """Every shipped module row at the tier's ceiling: the system LITE and GUEST policies."""
    out = {}
    for row in MODULE_ROWS:
        actions = actions_for(row, row.ceiling[tier])
        if actions:
            out[row.feature] = tuple(sorted(actions))
    return out


# Access grants (ADR-005, 003 plan A2): which rows and scope dimensions each module service gets.
SERVICE_ROWS: dict[str, tuple[str, ...]] = {"forms": ("feat:checklists",)}
SERVICE_DIMENSIONS: dict[str, tuple[str, ...]] = {
    "forms": ("checklist_ids", "department_ids", "checklist_tag_ids"),
}
# Rows whose data selection includes checklists (002 plan A18): the ceiling compares it.
CHECKLIST_FEATURES: frozenset[str] = frozenset({"feat:checklists"})


def tier_violations(tier: str, grants: Mapping[str, Iterable[str]]) -> list[tuple[str, str, str]]:
    """(feature, action, reason) for each requested action the catalogue or tier refuses.

    Reasons: unknown_feature, unknown_action, coming_soon, above_licence.
    """
    out: list[tuple[str, str, str]] = []
    for feature, actions in grants.items():
        row = BY_FEATURE.get(feature)
        for action in sorted(actions):
            if row is None:
                out.append((feature, action, "unknown_feature"))
            elif action not in actions_for(row, "full"):
                out.append((feature, action, "unknown_action"))
            elif row.coming_soon:
                out.append((feature, action, "coming_soon"))
            elif action not in actions_for(row, row.ceiling[tier]):
                out.append((feature, action, "above_licence"))
    return out
