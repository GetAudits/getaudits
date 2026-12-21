"""Actions internal `assignee_gaps` and `configuration_gaps` for configuration health (009 T12;
FR-009-17; plan A9)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_actions.internal_app import create_actions_internal_app
from getaudits_shared.ids import new_id

NORTH, SOUTH, WEST = "b" * 32, "d" * 32, "e" * 32
SAFETY, STOCK, CLEAN = "1" * 32, "2" * 32, "3" * 32
KITCHEN = "4" * 32


@pytest.fixture(scope="module")
def internal(migrated_db):
    app = create_actions_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as client:
        yield client


def invoke(internal, tenant, op, **args):
    return internal.post("/invoke", json={"op": op, "tenant_id": tenant, "args": args}).json()


def rule(db_rows, tenant, rule_type, locations=(), *, default=False, status=1):
    db_rows(
        tenant,
        "INSERT INTO actions.assignee_rules (tenant_id, id, name, rule_type, location_ids,"
        " is_default, status) VALUES (%s, %s, 'Rule', %s, %s, %s, %s)",
        (tenant, new_id(), rule_type, list(locations), default, status),
    )


def configuration(db_rows, tenant, checklists=(), departments=(), *, default=False, status=1):
    db_rows(
        tenant,
        "INSERT INTO actions.configurations (tenant_id, id, name, action_type, apply_mode,"
        " is_default, scope_checklist_ids, scope_department_ids, status)"
        " VALUES (%s, %s, 'Config', 'Corrective', 'on_failure', %s, %s, %s, %s)",
        (tenant, new_id(), default, list(checklists), list(departments), status),
    )


def test_locations_without_an_assignee_rule(internal, db_rows, tenant):
    rule(db_rows, tenant, "location", [NORTH])
    rule(db_rows, tenant, "checklist_location", [SOUTH])
    rule(db_rows, tenant, "location", [WEST], status=2)  # archived: covers nothing
    out = invoke(internal, tenant, "assignee_gaps", location_ids=[NORTH, SOUTH, WEST])
    assert out["result"] == {"locationIds": [WEST]}
    # A default rule reaches every location.
    rule(db_rows, tenant, "location", default=True)
    out = invoke(internal, tenant, "assignee_gaps", location_ids=[NORTH, SOUTH, WEST])
    assert out["result"] == {"locationIds": []}
    # Another tenant's rules count for nothing.
    out = invoke(internal, new_id(), "assignee_gaps", location_ids=[NORTH])
    assert out["result"] == {"locationIds": [NORTH]}


def test_checklists_without_an_action_configuration(internal, db_rows, tenant):
    configuration(db_rows, tenant, checklists=[SAFETY])
    configuration(db_rows, tenant, departments=[KITCHEN])
    configuration(db_rows, tenant, checklists=[CLEAN], status=2)
    checklists = [
        {"id": SAFETY, "departmentIds": []},
        {"id": STOCK, "departmentIds": [KITCHEN]},
        {"id": CLEAN, "departmentIds": []},
    ]
    out = invoke(internal, tenant, "configuration_gaps", checklists=checklists)
    assert out["result"] == {"checklistIds": [CLEAN]}
    configuration(db_rows, tenant, default=True)
    out = invoke(internal, tenant, "configuration_gaps", checklists=checklists)
    assert out["result"] == {"checklistIds": []}


@pytest.mark.parametrize(
    ("op", "args"),
    [
        ("assignee_gaps", {"location_ids": ["nope"]}),
        ("assignee_gaps", {}),
        ("configuration_gaps", {"checklists": [{"id": "nope"}]}),
        ("configuration_gaps", {"checklists": "x"}),
    ],
)
def test_bad_arguments_are_refused(internal, tenant, op, args):
    out = invoke(internal, tenant, op, **args)
    assert out["ok"] is False and out["error"]["code"] == "invalid_request"
