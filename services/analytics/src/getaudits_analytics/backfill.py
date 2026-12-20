"""Backfill: load the audits and actions that existed before analytics was turned on (007 T15;
FR-007-33; plan A15; AC-007-10).

Audits: page through the audits service's `submitted_ids` and replace each audit's copy exactly
as the consumer does for `audit.submitted` (one tenant transaction per audit), so running it
again changes nothing. Actions: ask the actions service to `snapshot` every current action; it
sends `action.changed` events with `change: "snapshot"`, which the consumer applies (copies are
keyed by action id, so repeats are harmless).

A run can stop at a deadline and return a cursor to resume from; the migration function uses
that to stay inside its time limit. From a shell (settings from the environment, one or more
tenants; the analytics service cannot list tenants, ADR-002):

    python -m getaudits_analytics.backfill --tenant <id> [--tenant <id> ...]
      GETAUDITS_DATABASE_URL                       analytics_app connection
      GETAUDITS_AUDITS_FUNCTION or _INVOKE_URL     audits internal function
      GETAUDITS_ACTIONS_FUNCTION or _INVOKE_URL    actions internal function
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from typing import Any, Literal

from getaudits_shared.db import make_pool, tenant_transaction
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict, field_validator

from getaudits_analytics import facts
from getaudits_analytics.consumer_app import reader
from getaudits_analytics.internal import Transport, call, transport_for

PAGE = 500
_ID = re.compile(r"^[0-9a-f]{32}$")


class Cursor(BaseModel):
    """Where a stopped run resumes: the phase and the last id it finished."""

    model_config = ConfigDict(extra="forbid")

    phase: Literal["audits", "actions"]
    after: str | None = None

    @field_validator("after")
    @classmethod
    def _id(cls, value: str | None) -> str | None:
        if value is not None and not _ID.match(value):
            raise ValueError("after must be a 32 character id")
        return value


def _past(deadline: float | None) -> bool:
    return deadline is not None and time.monotonic() >= deadline


async def backfill_tenant(
    pool: AsyncConnectionPool,
    tenant_id: str,
    audits: Transport | None,
    actions: Transport | None,
    *,
    start: Cursor | None = None,
    deadline: float | None = None,
    page: int = PAGE,
) -> dict[str, Any]:
    """Run (or resume) one tenant's backfill. `deadline` is a `time.monotonic()` value: after a
    page finishes past it, the run stops and returns `next` to resume from."""
    cursor = start or Cursor(phase="audits")
    loaded = skipped = sent = 0
    read = reader(audits)

    if cursor.phase == "audits":
        after = cursor.after
        while True:
            listed = (
                await call(audits, "audits", "submitted_ids", tenant_id, after=after, limit=page)
            )["ids"]
            for audit_id in listed:
                event = Event(
                    id=new_id(),
                    kind="audit.submitted",
                    tenant_id=tenant_id,
                    at=utc_now(),
                    producer="analytics",
                    data={"audit_id": audit_id},
                )
                async with tenant_transaction(pool, tenant_id) as cur:
                    await facts.apply_submitted(cur, event, read)
                    await cur.execute(
                        "SELECT 1 FROM analytics.audit_facts WHERE audit_id = %s", (audit_id,)
                    )
                    found = await cur.fetchone()
                if found:
                    loaded += 1
                else:
                    skipped += 1  # archived or reopened since it was listed
            if len(listed) < page:
                break
            after = listed[-1]
            if _past(deadline):
                return _result(loaded, skipped, sent, Cursor(phase="audits", after=after))
        cursor = Cursor(phase="actions")

    after = cursor.after
    while True:
        answer = await call(actions, "actions", "snapshot", tenant_id, after=after, limit=page)
        sent += int(answer["count"])
        after = answer["next"]
        if not after:
            break
        if _past(deadline):
            return _result(loaded, skipped, sent, Cursor(phase="actions", after=after))
    return _result(loaded, skipped, sent, None)


def _result(loaded: int, skipped: int, sent: int, nxt: Cursor | None) -> dict[str, Any]:
    return {
        "audits": loaded,
        "skipped": skipped,
        "actions": sent,
        "next": nxt.model_dump() if nxt else None,
    }


def _tenant(value: str) -> str:
    if not _ID.match(value):
        raise argparse.ArgumentTypeError("a tenant id is 32 lowercase hex characters")
    return value


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m getaudits_analytics.backfill")
    parser.add_argument("--tenant", action="append", required=True, type=_tenant)
    return parser.parse_args(argv)


async def _main(tenants: list[str]) -> list[dict[str, Any]]:
    url = os.environ.get("GETAUDITS_DATABASE_URL", "")
    if not url:
        raise SystemExit("GETAUDITS_DATABASE_URL is not set")
    audits = transport_for(
        os.environ.get("GETAUDITS_AUDITS_FUNCTION"), os.environ.get("GETAUDITS_AUDITS_INVOKE_URL")
    )
    actions = transport_for(
        os.environ.get("GETAUDITS_ACTIONS_FUNCTION"),
        os.environ.get("GETAUDITS_ACTIONS_INVOKE_URL"),
    )
    pool = make_pool(conninfo=url, min_size=1, max_size=1)
    await pool.open()
    try:
        return [{"tenant": t, **await backfill_tenant(pool, t, audits, actions)} for t in tenants]
    finally:
        await pool.close()


def main(argv: list[str] | None = None) -> None:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    results = asyncio.run(_main(args.tenant), loop_factory=asyncio.SelectorEventLoop)
    for result in results:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
