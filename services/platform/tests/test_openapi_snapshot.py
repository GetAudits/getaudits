"""OpenAPI contract guard (FR-001-14): snapshot and breaking-change check."""

import copy
import json

import pytest
from getaudits_platform.export_openapi import (
    SCHEMA_FILE,
    breaking_changes,
    current_schema,
    main,
    render,
)


def test_export_is_reproducible():
    assert render(current_schema()) == render(current_schema())


def test_committed_schema_matches_the_code():
    """Fails on any API change not recorded by re-running the export."""
    assert SCHEMA_FILE.exists(), "run python -m getaudits_platform.export_openapi"
    assert SCHEMA_FILE.read_text(encoding="utf-8") == render(current_schema())


def test_check_mode_reports_a_stale_file(tmp_path, monkeypatch):
    import getaudits_platform.export_openapi as module

    stale = tmp_path / "openapi.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(module, "SCHEMA_FILE", stale)
    assert main(["--check"]) == 1
    assert main([]) == 0
    assert main(["--check"]) == 0


def test_the_contract_has_the_pilot_paths():
    paths = current_schema()["paths"]
    for path in [
        "/api/platform/health",
        "/api/platform/me",
        "/api/platform/companies",
        "/api/platform/companies/{company_id}",
        "/api/platform/companies/{company_id}/archive",
        "/api/platform/locations",
        "/api/platform/locations/{location_id}",
        "/api/platform/locations/{location_id}/archive",
        "/api/platform/hierarchy-nodes",
    ]:
        assert path in paths


@pytest.fixture
def schema():
    return copy.deepcopy(current_schema())


def test_no_breaking_change_against_itself(schema):
    assert breaking_changes(schema, copy.deepcopy(schema)) == []


def test_removed_path_is_breaking(schema):
    new = copy.deepcopy(schema)
    del new["paths"]["/api/platform/hierarchy-nodes"]
    assert breaking_changes(schema, new) == ["removed path /api/platform/hierarchy-nodes"]


def test_removed_operation_is_breaking(schema):
    new = copy.deepcopy(schema)
    del new["paths"]["/api/platform/companies"]["post"]
    assert breaking_changes(schema, new) == ["removed operation POST /api/platform/companies"]


def test_removed_field_is_breaking(schema):
    new = copy.deepcopy(schema)
    del new["components"]["schemas"]["CompanyOut"]["properties"]["code"]
    assert "removed field CompanyOut.code" in breaking_changes(schema, new)


def test_newly_required_field_is_breaking(schema):
    new = copy.deepcopy(schema)
    new["components"]["schemas"]["CompanyIn"]["required"].append("description")
    assert breaking_changes(schema, new) == ["field became required CompanyIn.description"]


def test_added_field_is_not_breaking(schema):
    new = copy.deepcopy(schema)
    new["components"]["schemas"]["CompanyOut"]["properties"]["extra"] = {"type": "string"}
    assert breaking_changes(schema, new) == []


def test_new_major_version_allows_breaking_changes(schema):
    new = copy.deepcopy(schema)
    del new["paths"]["/api/platform/hierarchy-nodes"]
    new["info"]["version"] = "1.0.0"
    assert breaking_changes(schema, new) == []


def test_against_flag_fails_on_a_breaking_change(tmp_path, schema):
    old = copy.deepcopy(schema)
    old["paths"]["/api/platform/gone"] = {"get": {}}
    path = tmp_path / "old.json"
    path.write_text(json.dumps(old), encoding="utf-8")
    assert main(["--against", str(path)]) == 1
    path.write_text(json.dumps(schema), encoding="utf-8")
    assert main(["--against", str(path)]) == 0
