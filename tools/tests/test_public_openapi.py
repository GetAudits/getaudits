"""The public API reference (feature 011 T12; FR-011-11; AC-011-08; plan A12)."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from getaudits_shared.openapi_export import breaking_changes

TOOL = Path(__file__).resolve().parents[1] / "public_openapi.py"
_spec = importlib.util.spec_from_file_location("public_openapi", TOOL)
assert _spec is not None and _spec.loader is not None
public_openapi = importlib.util.module_from_spec(_spec)
sys.modules["public_openapi"] = public_openapi
_spec.loader.exec_module(public_openapi)

METHODS = ("get", "put", "post", "delete", "patch")


@pytest.fixture(scope="module")
def document() -> dict[str, Any]:
    return public_openapi.current_document()


def _refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        found = [node["$ref"]] if isinstance(node.get("$ref"), str) else []
        return found + [r for value in node.values() for r in _refs(value)]
    if isinstance(node, list):
        return [r for value in node for r in _refs(value)]
    return []


def _resolve(doc: dict[str, Any], ref: str) -> Any:
    assert ref.startswith("#/"), ref
    node: Any = doc
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def test_committed_files_are_current(document) -> None:
    text = public_openapi.render_document(document)
    assert public_openapi.DOCUMENT.read_text(encoding="utf-8") == text
    assert public_openapi.SERVED_COPY.read_text(encoding="utf-8") == text
    assert public_openapi.main(["--check"]) == 0


def test_document_validates(document) -> None:
    """OpenAPI 3.1 structure: every reference resolves, every operation is complete."""
    assert document["openapi"] == "3.1.0"
    assert document["info"]["version"] == public_openapi.VERSION
    for ref in _refs(document):
        _resolve(document, ref)
    operation_ids = []
    for path, operations in document["paths"].items():
        assert path.startswith("/v1/"), path
        declared = set(re.findall(r"{(\w+)}", path))
        for method, op in operations.items():
            assert method in METHODS, (path, method)
            operation_ids.append(op["operationId"])
            assert op.get("summary"), f"{method.upper()} {path} has no summary"
            assert any(s.startswith("2") for s in op["responses"]), (path, method)
            for status in public_openapi.ERRORS:
                assert status in op["responses"], (path, method, status)
            in_path = {p["name"] for p in op.get("parameters", []) if p["in"] == "path"}
            assert in_path == declared, (path, method)
    assert len(operation_ids) == len(set(operation_ids))
    assert "HTTPValidationError" not in json.dumps(document)


def test_errors_and_limits_are_described(document) -> None:
    error = document["components"]["schemas"]["Error"]["properties"]["error"]
    assert error["required"] == ["code", "message", "details", "requestId"]
    assert "Retry-After" in document["components"]["responses"]["E429"]["headers"]
    assert document["components"]["securitySchemes"]["apiKey"]["scheme"] == "bearer"
    assert "best-effort" in document["info"]["description"]


def test_every_public_path_has_its_service(document) -> None:
    from getaudits_platform.authorizer import service_for

    for path in document["paths"]:
        assert service_for(path.split("{")[0].rstrip("/")) is not None, path


def test_contract_refuses_a_removed_or_renamed_field(document) -> None:
    assert breaking_changes(document, document) == []
    removed = copy.deepcopy(document)
    del removed["components"]["schemas"]["PublicAction"]["properties"]["status"]
    assert breaking_changes(document, removed) == ["removed field PublicAction.status"]
    renamed = copy.deepcopy(document)
    props = renamed["components"]["schemas"]["PublicLocation"]["properties"]
    props["externalRef"] = props.pop("externalId")
    assert "removed field PublicLocation.externalId" in breaking_changes(document, renamed)
    dropped = copy.deepcopy(document)
    del dropped["paths"]["/v1/occurrences"]
    assert breaking_changes(document, dropped) == ["removed path /v1/occurrences"]
    major = copy.deepcopy(removed)
    major["info"]["version"] = "2.0.0"
    assert breaking_changes(document, major) == []


def test_against_fails_on_a_breaking_change(tmp_path, document, capsys) -> None:
    old = copy.deepcopy(document)
    old["components"]["schemas"]["PublicAction"]["properties"]["retired"] = {"type": "string"}
    base = tmp_path / "base.json"
    base.write_text(json.dumps(old), encoding="utf-8")
    assert public_openapi.main(["--against", str(base)]) == 1
    assert "breaking: removed field PublicAction.retired" in capsys.readouterr().out


def test_merge_refuses_a_path_in_two_services() -> None:
    part = {"paths": {"/v1/x": {"get": {"responses": {}}}}, "components": {"schemas": {}}}
    with pytest.raises(ValueError, match="served by both a and b"):
        public_openapi.merge([("a", part), ("b", part)], route=lambda _: "a")
    one = {"paths": {}, "components": {"schemas": {"S": {"type": "string"}}}}
    two = {"paths": {}, "components": {"schemas": {"S": {"type": "integer"}}}}
    with pytest.raises(ValueError, match="schema S differs"):
        public_openapi.merge([("a", one), ("b", two)])


def test_merge_refuses_a_path_the_gateway_sends_elsewhere() -> None:
    """CodeAnt on #403: a platform path under /v1/audits would be served by the audits app."""
    part = {"paths": {"/v1/audits/extra": {"get": {"responses": {}}}}, "components": {}}
    with pytest.raises(ValueError, match="declared by platform but routed to audits"):
        public_openapi.merge([("platform", part)])


def test_merge_refuses_a_service_error_of_another_shape() -> None:
    """CodeAnt on #403: a service's own `Error` is not silently replaced by the shared one."""
    own = {"paths": {}, "components": {"schemas": {"Error": {"type": "string"}}}}
    with pytest.raises(ValueError, match="not the shared error shape"):
        public_openapi.merge([("a", own)])
    shared = {"paths": {}, "components": {"schemas": {"Error": public_openapi.ERROR_SCHEMA}}}
    assert public_openapi.merge([("a", shared)])["components"]["schemas"]["Error"] == (
        public_openapi.ERROR_SCHEMA
    )
