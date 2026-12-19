"""Feature access catalogue (feature 002 T3; FR-002-23, FR-002-24; AC-002-10; plan A3, A4, A5)."""

import pytest
from getaudits_platform.entitlements import COMPANY_ACTIONS, LOCATION_ACTIONS, SYSTEM_GRANTS
from getaudits_platform.features import (
    CATALOGUE,
    CONFIGURATION_ROWS,
    LEVELS,
    actions_for,
    tier_violations,
)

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
    assert SYSTEM_GRANTS["LITE"] == {"feat:checklists": view}
    assert SYSTEM_GRANTS["GUEST"] == {"feat:checklists": view}


def test_rows_of_modules_not_built_are_coming_soon_and_not_grantable():
    soon = [r for r in CATALOGUE if r.coming_soon]
    assert {"feat:dashboards", "feat:reports", "feat:schedules", "feat:tasks"} <= {
        r.feature for r in soon
    }
    violations = tier_violations("FULL", {"feat:reports": ["report:portal:view"]})
    assert violations == [("feat:reports", "report:portal:view", "coming_soon")]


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
    assert body["levels"] == ["off", "read", "edit", "full"]
