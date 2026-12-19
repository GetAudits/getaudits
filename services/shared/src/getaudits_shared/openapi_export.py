"""OpenAPI contract files for every service (FR-001-14; 003 T7).

Each service's `export_openapi` module calls `run` with its own schema and file. The output is
deterministic (sorted keys, two-space indent, final newline), so the file can be compared in CI.
A breaking change is a removed path, operation, schema or field, or a field that became
required, while the major version in `info.version` stays the same.
"""

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

METHODS = ("get", "put", "post", "delete", "patch", "head", "options")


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


def run(
    argv: list[str] | None,
    *,
    current_schema: Callable[[], dict[str, Any]],
    schema_file: Path,
    command: str,
) -> int:
    """Write the file; with --check fail if it is stale; with --against fail on breaking changes."""
    parser = argparse.ArgumentParser(description=f"Write {schema_file.name} for {command}")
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
        existing = schema_file.read_text(encoding="utf-8") if schema_file.exists() else ""
        if existing != text:
            print(f"{schema_file} is out of date; run python -m {command}")
            return 1
        return 0
    if not args.against:
        schema_file.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {schema_file}")
    return 0
