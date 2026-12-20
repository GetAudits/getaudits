"""Build the public API reference from each service's public app (feature 011 T12; plan A12).

    uv run python tools/public_openapi.py              write the document and its served copy
    uv run python tools/public_openapi.py --check      exit 1 if either file is out of date
    uv run python tools/public_openapi.py --against OLD.json
                                                       exit 1 on a breaking change from OLD

The merged document is committed as `docs/public-api/openapi.json` (FR-011-11). The platform
serves the same bytes at `GET /v1/openapi.json` and to the keys page, from a copy in its package
(`getaudits_platform/public_openapi.json`), because a service image holds only its own package.
A breaking change (a removed path, operation, schema or field, or a field that became required)
fails `--against` unless `info.version` gets a new major version (AC-011-08).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
DOCUMENT = REPO / "docs" / "public-api" / "openapi.json"
SERVED_COPY = REPO / "services" / "platform" / "src" / "getaudits_platform" / "public_openapi.json"
VERSION = "1.0.0"
DESCRIPTION = (
    "The GetAudits public API lets your other systems read reporting data and keep locations, "
    "people, departments, actions and schedules in step with GetAudits.\n\n"
    "Send an API key as `Authorization: Bearer <key>`. Make keys on the API keys page in "
    "Configuration; each key has permissions and may be limited to companies and locations. "
    "Each key may make 10 requests a second with bursts of 20, and 100,000 requests a day, "
    "applied on a best-effort basis; above that the API answers 429 with `Retry-After`.\n\n"
    'Errors use one shape: `{"error": {"code", "message", "details", "requestId"}}`. '
    "Lists use cursor pages: pass `cursor` from `nextCursor` to get the next page. "
    "Create requests accept an `Idempotency-Key` header; a repeat with the same key and body "
    "within 24 hours returns the first answer."
)


def _apps() -> list[tuple[str, Callable[[], Any]]]:
    """Each service's public app factory, imported late so `--help` needs no services."""
    from getaudits_actions.public_app import create_actions_public_app
    from getaudits_analytics.public_app import create_analytics_public_app
    from getaudits_audits.public_app import create_audits_public_app
    from getaudits_platform.public_app import create_platform_public_app
    from getaudits_schedules.public_app import create_schedules_public_app

    return [
        ("analytics", create_analytics_public_app),
        ("audits", create_audits_public_app),
        ("actions", create_actions_public_app),
        ("platform", create_platform_public_app),
        ("schedules", create_schedules_public_app),
    ]


# FastAPI's own validation schemas; the services answer every error in the GetAudits shape.
FASTAPI_ERRORS = ("HTTPValidationError", "ValidationError")
ERROR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["error"],
    "properties": {
        "error": {
            "type": "object",
            "required": ["code", "message", "details", "requestId"],
            "properties": {
                "code": {"type": "string", "description": "Stable error code"},
                "message": {"type": "string"},
                "details": {"description": "Field errors or other detail, or null"},
                "requestId": {"type": ["string", "null"]},
            },
        }
    },
}
ERRORS: dict[str, str] = {
    "401": "The key is missing, not valid, revoked or expired",
    "403": "The key lacks the permission, or the record is outside its companies and locations",
    "404": "Not found, or not in the key's organisation",
    "422": "The request is not valid; details name the fields",
    "429": "Over the key's limits; wait for Retry-After seconds",
}


def _error_responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation with FastAPI's 422 replaced by the shared GetAudits error answers."""
    responses = {
        status: body for status, body in operation.get("responses", {}).items() if status != "422"
    }
    for status in ERRORS:
        responses.setdefault(status, {"$ref": f"#/components/responses/E{status}"})
    return {**operation, "responses": dict(sorted(responses.items()))}


def _route(path: str) -> str | None:
    from getaudits_platform.authorizer import service_for

    return service_for(path.split("{")[0].rstrip("/"))


def merge(
    parts: list[tuple[str, dict[str, Any]]],
    route: Callable[[str], str | None] = _route,
) -> dict[str, Any]:
    """One OpenAPI 3.1 document from the services' documents.

    A path in two services, a path the gateway sends to another service, one schema name with
    two different bodies, or a service `Error` that is not the shared one is an error: the
    gateway sends each path to one service by its prefix (plan A4), and a client sees one schema
    per name (CodeAnt on #403).
    """
    paths: dict[str, Any] = {}
    schemas: dict[str, Any] = {}
    owner: dict[str, str] = {}
    for service, doc in parts:
        for path, operations in doc.get("paths", {}).items():
            if path in paths:
                raise ValueError(f"{path} is served by both {owner[path]} and {service}")
            if route(path) != service:
                raise ValueError(f"{path} is declared by {service} but routed to {route(path)}")
            paths[path] = {method: _error_responses(op) for method, op in operations.items()}
            owner[path] = service
        for name, body in doc.get("components", {}).get("schemas", {}).items():
            if name in FASTAPI_ERRORS:
                continue
            if name == "Error" and body != ERROR_SCHEMA:
                raise ValueError(f"schema Error of {service} is not the shared error shape")
            if name in schemas and schemas[name] != body:
                raise ValueError(f"schema {name} differs between services ({service})")
            schemas[name] = body
    return {
        "openapi": "3.1.0",
        "info": {"title": "GetAudits public API", "version": VERSION, "description": DESCRIPTION},
        "security": [{"apiKey": []}],
        "paths": dict(sorted(paths.items())),
        "components": {
            "schemas": dict(sorted({**schemas, "Error": ERROR_SCHEMA}.items())),
            "responses": {
                f"E{status}": {
                    "description": text,
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                    **(
                        {"headers": {"Retry-After": {"schema": {"type": "integer"}}}}
                        if status == "429"
                        else {}
                    ),
                }
                for status, text in ERRORS.items()
            },
            "securitySchemes": {
                "apiKey": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": "An API key from the API keys page in Configuration.",
                }
            },
        },
    }


def current_document() -> dict[str, Any]:
    return merge([(name, factory().openapi()) for name, factory in _apps()])


def render_document(document: dict[str, Any]) -> str:
    from getaudits_shared.openapi_export import render

    return render(document)


def main(argv: list[str] | None = None) -> int:
    from getaudits_shared.openapi_export import breaking_changes

    parser = argparse.ArgumentParser(description="Build the public API reference")
    parser.add_argument("--check", action="store_true", help="fail if a file is out of date")
    parser.add_argument("--against", type=Path, help="fail on breaking changes from this file")
    args = parser.parse_args(argv)
    document = current_document()
    text = render_document(document)
    if args.against:
        old = json.loads(args.against.read_text(encoding="utf-8"))
        problems = breaking_changes(old, document)
        for problem in problems:
            print(f"breaking: {problem}")
        if problems:
            return 1
    if args.check:
        stale = [p for p in (DOCUMENT, SERVED_COPY) if not p.exists() or _read(p) != text]
        for path in stale:
            print(f"{path.relative_to(REPO)} is out of date; run python tools/public_openapi.py")
        return 1 if stale else 0
    if not args.against:
        for path in (DOCUMENT, SERVED_COPY):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {path.relative_to(REPO)}")
    return 0


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
