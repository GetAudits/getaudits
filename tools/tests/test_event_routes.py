"""The Terraform event routes match getaudits_shared.events.ROUTES (feature 013)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("export", ROOT / "tools" / "export_event_routes.py")
assert _spec is not None and _spec.loader is not None
export = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export)


def test_routes_file_is_current() -> None:
    assert export.main(["--check"]) == 0


def test_every_consumer_has_kinds() -> None:
    routes = json.loads(export.TARGET.read_text(encoding="utf-8"))
    assert routes
    assert all(kinds for kinds in routes.values())
