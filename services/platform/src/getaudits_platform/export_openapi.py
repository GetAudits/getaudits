"""Write the platform service's OpenAPI schema to `services/platform/openapi.json` (FR-001-14).

    python -m getaudits_platform.export_openapi            write the file
    python -m getaudits_platform.export_openapi --check    exit 1 if the file is out of date
    python -m getaudits_platform.export_openapi --against OLD.json
                                                           exit 1 on a breaking change from OLD

The output is deterministic (sorted keys, two-space indent, final newline), so the file can be
compared in CI. A breaking change is a removed path, operation, schema or field, or a field that
became required, while the major version in `info.version` stays the same.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from getaudits_platform.app import create_app

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "openapi.json"
METHODS = ("get", "put", "post", "delete", "patch", "head", "options")


def current_schema() -> dict[str, Any]:
    return create_app().openapi()


def render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _major(schema: dict[str, Any]) -> str:
    return str(schema.get("info", {}).get("version", "0")).split(".")[0]


def breaking_changes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """List breaking changes from `old` to `new`; empty when the major version went up."""
    if _major(new) != _major(old):
        return []
    problems: list[str] = []
    old_paths, new_paths = old.get("paths", {}), new.get("paths", {})
    for path, operations in old_paths.items():
        if path not in new_paths:
            problems.append(f"removed path {path}")
            continue
        for method in METHODS:
            if method in operations and method not in new_paths[path]:
                problems.append(f"removed operation {method.upper()} {path}")
    old_schemas = old.get("components", {}).get("schemas", {})
    new_schemas = new.get("components", {}).get("schemas", {})
    for name, body in old_schemas.items():
        if name not in new_schemas:
            problems.append(f"removed schema {name}")
            continue
        new_body = new_schemas[name]
        for field in body.get("properties", {}):
            if field not in new_body.get("properties", {}):
                problems.append(f"removed field {name}.{field}")
        newly_required = set(new_body.get("required", [])) - set(body.get("required", []))
        problems.extend(f"field became required {name}.{f}" for f in sorted(newly_required))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the file is out of date")
    parser.add_argument("--against", type=Path, help="fail on breaking changes from this file")
    args = parser.parse_args(argv)
    schema = current_schema()
    text = render(schema)
    if args.against:
        problems = breaking_changes(json.loads(args.against.read_text(encoding="utf-8")), schema)
        for problem in problems:
            print(f"breaking: {problem}")
        if problems:
            return 1
    if args.check:
        existing = SCHEMA_FILE.read_text(encoding="utf-8") if SCHEMA_FILE.exists() else ""
        if existing != text:
            print(f"{SCHEMA_FILE} is out of date; run python -m getaudits_platform.export_openapi")
            return 1
        return 0
    if not args.against:
        SCHEMA_FILE.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {SCHEMA_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
