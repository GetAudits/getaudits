"""Makes the paid plans in Razorpay (feature 022 T6; FR-022-09; AC-022-06).

    RAZORPAY_KEY_ID=... RAZORPAY_KEY_SECRET=... \\
        uv run python tools/razorpay_setup.py --stage dev --secret-out <file outside this folder>

For each plan and billing cycle in the platform's `plans.json` it finds the Razorpay plan this
tool made before (by its notes, price and period) or makes it, and writes the id under the stage
in `plans.json`: commit that file. A Razorpay plan's price cannot change, so a new price makes a
new plan and leaves the old one for the people already on it.

It writes the JSON for the Secrets Manager secret `getaudits-<stage>-razorpay` (keys and a webhook
secret, which goes into Razorpay's webhook settings too) to the file named, and prints no secret.
The keys come from the environment so they stay out of the shell's history of arguments. An
existing file's webhook secret is kept, so running again does not break the webhook.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path
from typing import Any

from getaudits_platform.billing import PLANS_FILE, bundled_catalogue
from getaudits_platform.razorpay import API, ProviderError, Razorpay

ROOT = Path(__file__).resolve().parent.parent


def _made_before(plan: dict[str, Any], key: str, cycle: str, amount: int) -> bool:
    item = plan.get("item") or {}
    notes = plan.get("notes") or {}
    return (
        isinstance(notes, dict)
        and notes.get("getaudits") == key
        and plan.get("period") == cycle
        and plan.get("interval") == 1
        and item.get("amount") == amount
        and item.get("currency") == "INR"
    )


def set_up(client: Razorpay, stage: str, path: Path) -> list[str]:
    """Finds or makes each plan, saves the ids in `path` and returns a line for each."""
    catalogue = json.loads(path.read_text(encoding="utf-8"))
    existing = client.list_plans()
    lines = []
    for plan in catalogue["plans"]:
        for cycle, price in plan["cycles"].items():
            key, amount = f"{plan['code']}_{cycle}", price["amountPaise"]
            found = next((p for p in existing if _made_before(p, key, cycle, amount)), None)
            made = found or client.create_plan(
                period=cycle,
                name=f"GetAudits {plan['name']}, {cycle}",
                amount_paise=amount,
                notes={"getaudits": key},
            )
            price.setdefault("providerPlanIds", {})[stage] = made["id"]
            # Saved after each one, so a failure part way loses nothing.
            path.write_text(json.dumps(catalogue, indent=2) + "\n", encoding="utf-8", newline="\n")
            lines.append(f"{key}: {made['id']} ({'already there' if found else 'made'})")
    bundled_catalogue(stage, path)  # refuses a malformed file
    return lines


def write_secret(out: Path, key_id: str, key_secret: str) -> None:
    held = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    secret = {
        "keyId": key_id,
        "keySecret": key_secret,
        "webhookSecret": held.get("webhookSecret") or secrets.token_urlsafe(32),
    }
    out.touch(mode=0o600, exist_ok=True)
    out.chmod(0o600)  # a file from before keeps its own permissions through touch
    out.write_text(json.dumps(secret, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the paid plans in Razorpay")
    parser.add_argument("--stage", required=True, choices=("dev", "staging", "prod"))
    parser.add_argument("--secret-out", required=True, type=Path)
    parser.add_argument("--plans", type=Path, default=PLANS_FILE, help=argparse.SUPPRESS)
    parser.add_argument("--base-url", default=API, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    key_id = os.environ.get("RAZORPAY_KEY_ID", "")
    key_secret = os.environ.get("RAZORPAY_KEY_SECRET", "")
    if not key_id or not key_secret:
        print("Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET first.")
        return 1
    if args.stage != "prod" and key_id.startswith("rzp_live_"):
        print("These are live keys. Use Razorpay's test keys for this stage.")
        return 1
    if args.stage == "prod" and not key_id.startswith("rzp_live_"):
        print("These are not live keys. The prod stage takes real payments.")
        return 1
    if args.secret_out.resolve().is_relative_to(ROOT):
        print("Write the secret outside the repository.")
        return 1
    try:
        lines = set_up(Razorpay(key_id, key_secret, args.base_url), args.stage, args.plans)
    except ProviderError as exc:
        print(f"Razorpay refused: {exc.description}")
        return 1
    write_secret(args.secret_out, key_id, key_secret)
    print("\n".join(lines))
    print(f"Plan ids saved in {args.plans.name}: commit it.")
    print(f"Store {args.secret_out} as the secret getaudits-{args.stage}-razorpay, then delete it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
