"""Send the state of every published checklist again (005 T2; 005 plan A6).

Checklists published before the audits service existed reached no one. Run once after the first
deploy of feature 005, and any time the audits copy must be rebuilt; the consumer keeps the latest
state, so running it twice does no harm.

    uv run python -m getaudits_forms.republish --tenant <id> [--tenant <id> ...]

`GETAUDITS_DATABASE_URL` connects as `forms_app`, which sees one tenant at a time, so the tenant
ids (from the platform's tenants list) are passed in.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from collections.abc import Sequence

from getaudits_shared.db import make_pool, tenant_transaction
from psycopg_pool import AsyncConnectionPool

from getaudits_forms.events import checklist_changed


async def republish_tenant(pool: AsyncConnectionPool, tenant_id: str) -> int:
    """Enqueue `checklist.changed` for each published checklist of one tenant; returns the count."""
    async with tenant_transaction(pool, tenant_id) as cur:
        await cur.execute(
            "SELECT id FROM forms.checklists WHERE published_version_id IS NOT NULL ORDER BY id"
        )
        ids = [row["id"] for row in await cur.fetchall()]
        sent = 0
        for checklist_id in ids:
            if await checklist_changed(cur, checklist_id) is not None:
                sent += 1
    return sent


async def _run(url: str, tenants: Sequence[str]) -> dict[str, int]:
    pool = make_pool(conninfo=url, min_size=1, max_size=1)
    await pool.open(wait=True, timeout=20)
    try:
        return {tenant: await republish_tenant(pool, tenant) for tenant in tenants}
    finally:
        await pool.close()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tenant", action="append", required=True, help="tenant id; repeat")
    args = parser.parse_args(argv)
    url = os.environ.get("GETAUDITS_DATABASE_URL", "")
    if not url:
        raise SystemExit("GETAUDITS_DATABASE_URL is not set")
    counts = asyncio.run(_run(url, args.tenant), loop_factory=asyncio.SelectorEventLoop)
    for tenant, sent in counts.items():
        print(f"{tenant}: {sent} checklists sent")


if __name__ == "__main__":
    main()
