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
    # Extra capabilities granted on top of a level (002 FR-002-23; 004 plan A5): name to the
    # licence tiers allowed to hold it. An extra needs at least read on its row.
    extras: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def actions_for(row: Row, level: str) -> frozenset[str]:
    return frozenset(f"{row.entity}:portal:{verb}" for verb in LEVEL_VERBS[level])


def extra_action(row: Row, name: str) -> str:
    return f"{row.entity}:portal:{name}"


def extra_actions(row: Row) -> dict[str, str]:
    """Action name to extra name, for every extra the row offers."""
    return {extra_action(row, name): name for name in row.extras}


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
    # 011 T1, FR-011-01: public API keys are managed with configuration full access.
    Row("feat:api_keys", "api_key", "API keys", "configuration"),
    # 009 T14, FR-009-18: governance (location capture, photo stamps, date format) is set with
    # configuration access; Full users only, like every configuration row.
    Row("feat:governance", "governance", "Governance", "configuration"),
    # 009 T16, FR-009-21: the audit trail of every module, read and exported with configuration
    # access (Full users only); nothing in it is ever changed.
    Row("feat:audit_trail", "audit_trail", "Audit trail", "configuration"),
    # 010 T1 (plan A10, FR-010-01): the tenant's AI switch and notice, with configuration
    # access (Full users only).
    Row("feat:ai_settings", "ai_setting", "AI settings", "configuration"),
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
    # 004 plan A5, spec Q3: managers plan schedules; Lite and Guest read their own occurrences.
    Row(
        "feat:schedules",
        "schedule",
        "Schedules",
        "schedules",
        ceiling={"FULL": "full", "LITE": "read", "GUEST": "read"},
        extras={
            "skip": ("FULL", "LITE"),
            "lock": ("FULL",),
            "reassign": ("FULL",),
            "others": ("FULL", "LITE"),
        },
    ),
    # 005 plan A7, spec Q3: Full and Lite run audits, Guest reads them. Archive comes with the
    # full level, so only Full holds it; reopen is a Full-only extra.
    Row(
        "feat:audits",
        "audit",
        "Audits",
        "audits",
        ceiling={"FULL": "full", "LITE": "edit", "GUEST": "read"},
        extras={"others": ("FULL", "LITE"), "reopen": ("FULL",)},
    ),
    # 006 FR-006-44, plan A22: Full and Lite raise and work actions, Guest reads them; reviewing,
    # reopening and approving due date changes are Full-only extras.
    Row(
        "feat:actions",
        "action",
        "Actions",
        "actions",
        ceiling={"FULL": "full", "LITE": "edit", "GUEST": "read"},
        extras={
            "others": ("FULL", "LITE"),
            "review": ("FULL",),
            "reopen": ("FULL",),
            "approve_extension": ("FULL",),
        },
    ),
    Row("feat:action_settings", "action_setting", "Action settings", "actions"),
    # Everyone reads reports; report settings (the full level) are for Full users.
    Row(
        "feat:reports",
        "report",
        "Reports",
        "reports",
        ceiling={"FULL": "full", "LITE": "read", "GUEST": "read"},
    ),
    Row("feat:distribution", "distribution", "Report distribution", "reports"),
    Row(
        "feat:notifications_admin",
        "notification_setting",
        "Notification settings",
        "notifications",
    ),
    # 007 FR-007-39, plan A13: everyone reads analytics; settings (full) and export are Full only.
    # Replaces the coming soon Dashboards row.
    Row(
        "feat:analytics",
        "analytics",
        "Analytics",
        "analytics",
        ceiling={"FULL": "full", "LITE": "read", "GUEST": "read"},
        extras={"export": ("FULL",)},
    ),
    # 009 T1 (plan, Constitution check): setting up approval workflows is configuration, for Full
    # users; deciding approvals is for the approvers each level names, Full or Lite (FR-009-02,
    # 05, 06), so Lite may hold edit. Guests neither set up nor decide.
    Row("feat:workflows", "workflow", "Workflows", "workflows"),
    Row(
        "feat:approvals",
        "approval",
        "Approvals",
        "workflows",
        ceiling={"FULL": "full", "LITE": "edit", "GUEST": "off"},
    ),
    # 009 T8: the media gallery (view) and media reports (create, T9) follow the person's scope
    # (BR-009-03). Full users browse and make reports; Lite users browse; Guests, who only read
    # records shared with them, do not see the gallery of evidence.
    Row(
        "feat:media",
        "media",
        "Media gallery",
        "media",
        ceiling={"FULL": "full", "LITE": "read", "GUEST": "off"},
    ),
    # 009 T21 (FR-009-25, 27): the lists of people seen and group audits are set up by Full
    # users in Configuration; starting audits with them needs only the audits row.
    Row("feat:people_seen", "person_seen", "People seen", "audits"),
    Row("feat:group_audits", "group_audit", "Group audits", "audits"),
    # 009 T23 (FR-009-29): action schedules raise task actions on a pattern; Full users set
    # them up, Lite users see them.
    Row(
        "feat:action_schedules",
        "action_schedule",
        "Action schedules",
        "actions",
        ceiling={"FULL": "full", "LITE": "read", "GUEST": "off"},
    ),
    # 010 T1 (plan A10): asking Copilot is `copilot:portal:view`, open to every tier that reads
    # analytics; what it reads is still limited by the person's analytics scope (T7). Saving a
    # draft needs the checklists row in forms, as any new checklist does.
    Row(
        "feat:copilot",
        "copilot",
        "Copilot",
        "copilot",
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
    _soon("feat:report_styles", "report_style", "Report styles", "reports", "edit", "read"),
    _soon("feat:settings", "setting", "Settings", "configuration", "off", "off"),
)

CATALOGUE: tuple[Row, ...] = CONFIGURATION_ROWS + MODULE_ROWS + COMING_SOON_ROWS
BY_FEATURE: dict[str, Row] = {row.feature: row for row in CATALOGUE}


def full_grants() -> dict[str, tuple[str, ...]]:
    """Every shipped row at full: the system FULL policy (Admin and Owner)."""
    rows = CONFIGURATION_ROWS + MODULE_ROWS
    return {
        row.feature: tuple(sorted(actions_for(row, "full") | set(extra_actions(row))))
        for row in rows
    }


def ceiling_grants(tier: str) -> dict[str, tuple[str, ...]]:
    """Every shipped module row at the tier's ceiling: the system LITE and GUEST policies."""
    out = {}
    for row in MODULE_ROWS:
        actions = actions_for(row, row.ceiling[tier])
        if actions:
            out[row.feature] = tuple(sorted(actions))
    return out


# Access grants (ADR-005, 003 plan A2): which rows and scope dimensions each module service gets.
SERVICE_ROWS: dict[str, tuple[str, ...]] = {
    "forms": ("feat:checklists",),
    "schedules": ("feat:schedules",),  # 004 plan A7
    # 005 plan A7; 009 T21: people seen and group audits live in the audits service.
    "audits": ("feat:audits", "feat:people_seen", "feat:group_audits"),
    # 006 plan A22; 009 T23: action schedules live in the actions service.
    "actions": ("feat:actions", "feat:action_settings", "feat:action_schedules"),
    "reports": ("feat:reports", "feat:distribution"),
    # 006 T24: distribution rules live in the notifications service, which sends them.
    "notifications": ("feat:notifications_admin", "feat:distribution"),
    # 007 plan A13: the action and schedule rows tell analytics which panels it may show.
    "analytics": ("feat:analytics", "feat:actions", "feat:schedules"),
    # 009 T1: the workflows service checks workflow set up and approval decisions; scope as audits.
    "workflows": ("feat:workflows", "feat:approvals"),
    # 009 T8: the media service checks the gallery row; scope as audits.
    "media": ("feat:media",),
    # 010 T1 (plan A10, A13): the copilot service checks its own rows and forwards the grant to
    # analytics for the read tools, so the grant carries the rows analytics checks too.
    "copilot": (
        "feat:copilot",
        "feat:ai_settings",
        "feat:analytics",
        "feat:actions",
        "feat:schedules",
        # 010 T4: Create with AI and Convert document need checklist create access.
        "feat:checklists",
    ),
    # 033: inviting people needs the same row as adding them in Users.
    "joining": ("feat:users",),
}
SERVICE_DIMENSIONS: dict[str, tuple[str, ...]] = {
    "forms": ("checklist_ids", "department_ids", "checklist_tag_ids"),
    "schedules": (
        "entity_ids",
        "location_ids",
        "checklist_ids",
        "department_ids",
        "checklist_tag_ids",
    ),
}
SERVICE_DIMENSIONS["audits"] = SERVICE_DIMENSIONS["schedules"]  # 005 plan A7
for _service in (
    "actions",
    "reports",
    "notifications",
    "analytics",
    "workflows",
    "media",
    "copilot",
    "joining",
):
    SERVICE_DIMENSIONS[_service] = SERVICE_DIMENSIONS["audits"]
# Rows whose data selection includes checklists (002 plan A18): the ceiling compares it.
CHECKLIST_FEATURES: frozenset[str] = frozenset({"feat:checklists"})


def tier_violations(tier: str, grants: Mapping[str, Iterable[str]]) -> list[tuple[str, str, str]]:
    """(feature, action, reason) for each requested action the catalogue or tier refuses.

    Reasons: unknown_feature, unknown_action, coming_soon, above_licence, extra_without_row.
    """
    out: list[tuple[str, str, str]] = []
    for feature, actions in grants.items():
        row = BY_FEATURE.get(feature)
        held = set(actions)
        for action in sorted(actions):
            if row is None:
                out.append((feature, action, "unknown_feature"))
                continue
            extra = extra_actions(row).get(action)
            if extra is None and action not in actions_for(row, "full"):
                out.append((feature, action, "unknown_action"))
            elif row.coming_soon:
                out.append((feature, action, "coming_soon"))
            elif extra is not None and tier not in row.extras[extra]:
                out.append((feature, action, "above_licence"))
            elif extra is not None and not actions_for(row, "read") <= held:
                out.append((feature, action, "extra_without_row"))
            elif extra is None and action not in actions_for(row, row.ceiling[tier]):
                out.append((feature, action, "above_licence"))
    return out
