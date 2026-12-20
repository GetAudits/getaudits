"""Write the notifications OpenAPI schema to `services/notifications/openapi.json` (006 T23).

python -m getaudits_notifications.export_openapi            write the file
python -m getaudits_notifications.export_openapi --check    exit 1 if the file is out of date
python -m getaudits_notifications.export_openapi --against OLD.json
                                               exit 1 on a breaking change from OLD
"""

import sys
from pathlib import Path
from typing import Any

from getaudits_shared.openapi_export import breaking_changes, render, run

from getaudits_notifications.app import create_app

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "openapi.json"
__all__ = ["SCHEMA_FILE", "breaking_changes", "current_schema", "main", "render"]


def current_schema() -> dict[str, Any]:
    return create_app().openapi()


def main(argv: list[str] | None = None) -> int:
    return run(
        argv,
        current_schema=current_schema,
        schema_file=SCHEMA_FILE,
        command="getaudits_notifications.export_openapi",
    )


if __name__ == "__main__":
    sys.exit(main())
