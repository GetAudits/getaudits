"""Write the event routes Terraform subscribes each queue with (feature 013, ADR-006).

`getaudits_shared.events.ROUTES` is the one source; this writes, per consuming service, the kinds
it receives to `deploy/terraform/dev/event_routes.json`. `--check` fails when the file is stale
(CI, tools/tests/test_event_routes.py), so the topic filters cannot drift from the code.

Usage: uv run python tools/export_event_routes.py [--check]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from getaudits_shared.events import SERVICES, kinds_for

TARGET = Path(__file__).resolve().parents[1] / "deploy" / "terraform" / "dev" / "event_routes.json"


def render() -> str:
    return json.dumps({service: kinds_for(service) for service in SERVICES}, indent=2) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print(f"{TARGET.name} is stale: run uv run python tools/export_event_routes.py")
            return 1
        return 0
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
