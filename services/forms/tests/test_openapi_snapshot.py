"""Forms OpenAPI contract (003 T7): the committed file matches the code; checks work."""

from getaudits_forms.export_openapi import SCHEMA_FILE, current_schema, main, render


def test_export_is_reproducible():
    assert render(current_schema()) == render(current_schema())


def test_committed_schema_matches_the_code():
    """Fails on any API change not recorded by re-running the export."""
    assert SCHEMA_FILE.exists(), "run python -m getaudits_forms.export_openapi"
    assert SCHEMA_FILE.read_text(encoding="utf-8") == render(current_schema())


def test_check_mode_reports_a_stale_file(tmp_path, monkeypatch):
    import getaudits_forms.export_openapi as module

    stale = tmp_path / "openapi.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(module, "SCHEMA_FILE", stale)
    assert main(["--check"]) == 1
    assert main([]) == 0
    assert main(["--check"]) == 0


def test_the_contract_has_the_checklist_paths():
    paths = current_schema()["paths"]
    for path in [
        "/api/forms/checklists",
        "/api/forms/checklists/{checklist_id}",
        "/api/forms/checklists/{checklist_id}/archive",
        "/api/forms/checklists/{checklist_id}/restore",
        "/api/forms/checklists/{checklist_id}/duplicate",
    ]:
        assert path in paths
