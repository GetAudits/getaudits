"""Feature access catalogue (feature 002 T3; FR-002-23, FR-002-24; AC-002-10; plan A3, A4, A5)."""

import pytest
from getaudits_platform.entitlements import COMPANY_ACTIONS, LOCATION_ACTIONS, SYSTEM_GRANTS
from getaudits_platform.features import (
    CATALOGUE,
    CONFIGURATION_ROWS,
    LEVELS,
    SERVICE_DIMENSIONS,
    SERVICE_ROWS,
    actions_for,
    extra_actions,
    tier_violations,
)
from getaudits_platform.policy_payload import extras_from_grants, grants_for, levels_from_grants

CONFIG_KEYS = {
    "feat:companies",
    "feat:locations",
    "feat:departments",
    "feat:tags",
    "feat:associations",
    "feat:hierarchy_nodes",
    "feat:custom_fields",
    "feat:users",
    "feat:roles",
    "feat:policies",
    "feat:api_keys",  # 011 T1: the demo portal API and webhooks page
    "feat:governance",  # 009 T14: the demo portal Governance page
    "feat:audit_trail",  # 009 T16: the demo portal Audit trail page
    "feat:ai_settings",  # 010 T1: the AI switch and notice (FR-010-01)
}


def test_configuration_rows_are_the_recorded_configuration_features():
    assert {r.feature for r in CONFIGURATION_ROWS} == CONFIG_KEYS


@pytest.mark.parametrize("row", CONFIGURATION_ROWS, ids=lambda r: r.feature)
def test_configuration_rows_are_full_only_for_the_full_tier(row):
    assert row.ceiling == {"FULL": "full", "LITE": "off", "GUEST": "off"}
    assert not row.coming_soon


def test_levels_are_bundles_of_actions_without_delete():
    row = next(r for r in CONFIGURATION_ROWS if r.feature == "feat:departments")
    assert LEVELS == ("off", "read", "edit", "full")
    assert actions_for(row, "off") == frozenset()
    assert actions_for(row, "read") == {"department:portal:view"}
    assert actions_for(row, "edit") == {
        "department:portal:view",
        "department:portal:create",
        "department:portal:edit",
    }
    assert actions_for(row, "full") == actions_for(row, "edit") | {"department:portal:archive"}
    every_action = {a for r in CATALOGUE for lvl in LEVELS for a in actions_for(r, lvl)}
    assert not any(a.endswith(":delete") for a in every_action)


def test_companies_and_locations_keep_the_001_action_names():
    companies = next(r for r in CONFIGURATION_ROWS if r.feature == "feat:companies")
    locations = next(r for r in CONFIGURATION_ROWS if r.feature == "feat:locations")
    assert actions_for(companies, "full") == set(COMPANY_ACTIONS)
    assert actions_for(locations, "full") == set(LOCATION_ACTIONS)


def test_system_full_grants_cover_every_configuration_row_at_full():
    for row in CONFIGURATION_ROWS:
        assert set(SYSTEM_GRANTS["FULL"][row.feature]) == actions_for(row, "full")


def test_checklists_row_is_live_with_the_003_ceilings():
    """003 plan A9: Full builds checklists; Lite and Guest read them."""
    row = next(r for r in CATALOGUE if r.feature == "feat:checklists")
    assert not row.coming_soon
    assert row.ceiling == {"FULL": "full", "LITE": "read", "GUEST": "read"}
    assert set(SYSTEM_GRANTS["FULL"]["feat:checklists"]) == actions_for(row, "full")
    view = ("checklist:portal:view",)
    assert SYSTEM_GRANTS["LITE"]["feat:checklists"] == view
    assert SYSTEM_GRANTS["GUEST"]["feat:checklists"] == view


def test_rows_of_modules_not_built_are_coming_soon_and_not_grantable():
    soon = [r for r in CATALOGUE if r.coming_soon]
    assert {"feat:audit_types", "feat:settings"} <= {r.feature for r in soon}
    violations = tier_violations("FULL", {"feat:audit_types": ["audit_type:portal:view"]})
    assert violations == [("feat:audit_types", "audit_type:portal:view", "coming_soon")]


def test_006_rows_are_live_with_their_ceilings_and_extras():
    """006 FR-006-44, plan A22."""
    rows = {r.feature: r for r in CATALOGUE}
    assert "feat:tasks" not in rows and "feat:distribution_list" not in rows
    actions = rows["feat:actions"]
    assert not actions.coming_soon
    assert actions.ceiling == {"FULL": "full", "LITE": "edit", "GUEST": "read"}
    assert dict(actions.extras) == {
        "others": ("FULL", "LITE"),
        "review": ("FULL",),
        "reopen": ("FULL",),
        "approve_extension": ("FULL",),
    }
    assert rows["feat:reports"].ceiling == {"FULL": "full", "LITE": "read", "GUEST": "read"}
    for feature in ("feat:action_settings", "feat:distribution", "feat:notifications_admin"):
        assert not rows[feature].coming_soon
        assert rows[feature].ceiling == {"FULL": "full", "LITE": "off", "GUEST": "off"}
    assert SYSTEM_GRANTS["LITE"]["feat:actions"] == (
        "action:portal:create",
        "action:portal:edit",
        "action:portal:view",
    )
    assert SYSTEM_GRANTS["GUEST"]["feat:reports"] == ("report:portal:view",)
    assert "feat:distribution" not in SYSTEM_GRANTS["LITE"]
    assert "action:portal:approve_extension" in SYSTEM_GRANTS["FULL"]["feat:actions"]
    assert tier_violations(
        "LITE", {"feat:actions": ["action:portal:view", "action:portal:review"]}
    ) == [("feat:actions", "action:portal:review", "above_licence")]
    assert SERVICE_ROWS["actions"] == (
        "feat:actions",
        "feat:action_settings",
        "feat:action_schedules",  # 009 T23
    )
    assert SERVICE_ROWS["reports"] == ("feat:reports", "feat:distribution")
    assert SERVICE_ROWS["notifications"] == ("feat:notifications_admin", "feat:distribution")
    for service in ("actions", "reports", "notifications"):
        assert SERVICE_DIMENSIONS[service] == SERVICE_DIMENSIONS["audits"]


def test_tier_caps_refuse_configuration_for_lite_and_guest():
    grants = {"feat:departments": ["department:portal:view"]}
    assert tier_violations("FULL", grants) == []
    assert tier_violations("LITE", grants) == [
        ("feat:departments", "department:portal:view", "above_licence")
    ]
    assert tier_violations("GUEST", grants)[0][2] == "above_licence"


def test_unknown_features_and_actions_are_refused():
    assert tier_violations("FULL", {"feat:nope": ["x:portal:view"]}) == [
        ("feat:nope", "x:portal:view", "unknown_feature")
    ]
    assert tier_violations("FULL", {"feat:departments": ["department:portal:delete"]}) == [
        ("feat:departments", "department:portal:delete", "unknown_action")
    ]


def test_catalogue_endpoint_lists_rows_for_any_signed_in_user(api, seeded):
    r = api.client.get(
        "/api/platform/permission-catalogue", headers=api.as_user(seeded["a"], "auditor")
    )
    assert r.status_code == 200, r.text
    body = r.json()
    rows = {row["feature"]: row for row in body["rows"]}
    assert set(rows) >= CONFIG_KEYS
    dept = rows["feat:departments"]
    assert dept["ceiling"] == {"FULL": "full", "LITE": "off", "GUEST": "off"}
    assert dept["actionsByLevel"]["read"] == ["department:portal:view"]
    assert dept["comingSoon"] is False
    assert dept["extras"] == []
    assert body["levels"] == ["off", "read", "edit", "full"]
    schedules = rows["feat:schedules"]
    assert {e["name"]: e["tiers"] for e in schedules["extras"]} == {
        "skip": ["FULL", "LITE"],
        "lock": ["FULL"],
        "reassign": ["FULL"],
        "others": ["FULL", "LITE"],
    }
    assert next(e for e in schedules["extras"] if e["name"] == "skip")["action"] == (
        "schedule:portal:skip"
    )


def test_schedules_row_is_live_with_the_004_ceilings_and_extras():
    """004 plan A5, spec Q3: Full manages schedules; Lite and Guest read them."""
    row = next(r for r in CATALOGUE if r.feature == "feat:schedules")
    assert not row.coming_soon
    assert row.ceiling == {"FULL": "full", "LITE": "read", "GUEST": "read"}
    assert set(extra_actions(row)) == {
        "schedule:portal:skip",
        "schedule:portal:lock",
        "schedule:portal:reassign",
        "schedule:portal:others",
    }
    # Admins hold every action, extras included; the system Lite and Guest sets hold none.
    assert set(SYSTEM_GRANTS["FULL"]["feat:schedules"]) == actions_for(row, "full") | set(
        extra_actions(row)
    )
    assert SYSTEM_GRANTS["LITE"]["feat:schedules"] == ("schedule:portal:view",)
    assert SYSTEM_GRANTS["GUEST"]["feat:schedules"] == ("schedule:portal:view",)


def test_extras_follow_the_tier_and_need_the_row():
    """AC-004-10."""
    skip_and_others = {"feat:schedules": ["schedule:portal:view", "schedule:portal:skip"]}
    assert tier_violations("LITE", skip_and_others) == []
    lock = {"feat:schedules": ["schedule:portal:view", "schedule:portal:lock"]}
    assert tier_violations("LITE", lock) == [
        ("feat:schedules", "schedule:portal:lock", "above_licence")
    ]
    assert tier_violations("GUEST", skip_and_others) == [
        ("feat:schedules", "schedule:portal:skip", "above_licence")
    ]
    without_row = {"feat:schedules": ["schedule:portal:skip"]}
    assert tier_violations("FULL", without_row) == [
        ("feat:schedules", "schedule:portal:skip", "extra_without_row")
    ]


def test_extras_round_trip_through_grants():
    levels = {"feat:schedules": "read"}
    extras = {"feat:schedules": ["others", "skip"]}
    grants = grants_for(levels, extras)
    assert grants["feat:schedules"] == (
        "schedule:portal:others",
        "schedule:portal:skip",
        "schedule:portal:view",
    )
    assert levels_from_grants(grants)["feat:schedules"] == "read"
    assert extras_from_grants(grants) == {"feat:schedules": ["others", "skip"]}
    assert grants_for(levels, {"feat:schedules": ["nope"]})["feat:schedules"][0] == (
        "schedule:portal:nope"
    )


def test_009_workflow_rows_are_live_with_their_ceilings():
    """009 T1: workflows are set up by Full users; approvals are decided by Full or Lite."""
    rows = {r.feature: r for r in CATALOGUE}
    workflows, approvals = rows["feat:workflows"], rows["feat:approvals"]
    assert not workflows.coming_soon and not approvals.coming_soon
    assert workflows.ceiling == {"FULL": "full", "LITE": "off", "GUEST": "off"}
    assert approvals.ceiling == {"FULL": "full", "LITE": "edit", "GUEST": "off"}
    assert "workflow:portal:archive" in SYSTEM_GRANTS["FULL"]["feat:workflows"]
    assert "feat:workflows" not in SYSTEM_GRANTS["LITE"]
    assert SYSTEM_GRANTS["LITE"]["feat:approvals"] == (
        "approval:portal:create",
        "approval:portal:edit",
        "approval:portal:view",
    )
    assert "feat:approvals" not in SYSTEM_GRANTS["GUEST"]
    assert tier_violations("GUEST", {"feat:approvals": ["approval:portal:view"]}) == [
        ("feat:approvals", "approval:portal:view", "above_licence")
    ]
    assert SERVICE_ROWS["workflows"] == ("feat:workflows", "feat:approvals")
    assert SERVICE_DIMENSIONS["workflows"] == SERVICE_DIMENSIONS["audits"]


def test_009_media_row_is_live_with_its_ceilings():
    """009 T8: Full browse and make media reports, Lite browse, Guests do not see the gallery."""
    media = {r.feature: r for r in CATALOGUE}["feat:media"]
    assert not media.coming_soon
    assert media.ceiling == {"FULL": "full", "LITE": "read", "GUEST": "off"}
    assert "media:portal:create" in SYSTEM_GRANTS["FULL"]["feat:media"]
    assert SYSTEM_GRANTS["LITE"]["feat:media"] == ("media:portal:view",)
    assert "feat:media" not in SYSTEM_GRANTS["GUEST"]
    assert SERVICE_ROWS["media"] == ("feat:media",)
    assert SERVICE_DIMENSIONS["media"] == SERVICE_DIMENSIONS["audits"]


def test_010_copilot_rows_and_grant():
    """010 T1 (plan A10): asking Copilot is the view action of `feat:copilot`, open to every
    licence tier that reads analytics; the AI switch is a configuration row (Full users only).
    The copilot service's grant also carries the rows analytics checks, so its read tools are
    scoped the same way as the person's own analytics (T7)."""
    copilot = {r.feature: r for r in CATALOGUE}["feat:copilot"]
    settings = {r.feature: r for r in CATALOGUE}["feat:ai_settings"]
    assert not copilot.coming_soon and not settings.coming_soon
    assert copilot.ceiling == {"FULL": "full", "LITE": "read", "GUEST": "read"}
    assert settings.ceiling == {"FULL": "full", "LITE": "off", "GUEST": "off"}
    assert "copilot:portal:view" in SYSTEM_GRANTS["LITE"]["feat:copilot"]
    assert "copilot:portal:view" in SYSTEM_GRANTS["GUEST"]["feat:copilot"]
    assert "ai_setting:portal:edit" in SYSTEM_GRANTS["FULL"]["feat:ai_settings"]
    assert "feat:ai_settings" not in SYSTEM_GRANTS["LITE"]
    assert SERVICE_ROWS["copilot"] == (
        "feat:copilot",
        "feat:ai_settings",
        "feat:analytics",
        "feat:actions",
        "feat:schedules",
        "feat:checklists",  # 010 T4
    )
    assert SERVICE_DIMENSIONS["copilot"] == SERVICE_DIMENSIONS["audits"]
