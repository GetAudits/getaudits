"""Reads and writes of the joining schema. Every query runs in one tenant's transaction."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

OPEN = ("to_confirm", "waiting")
# What people see: a waiting invitation past its end has expired.
SHOWN = """CASE WHEN i.state IN ('to_confirm', 'waiting') AND i.ends_at <= %(now)s
  THEN 'expired' ELSE i.state END"""
STATES = ("to_confirm", "waiting", "expired", "accepted", "withdrawn")
DEFAULTS: dict[str, Any] = {"days": 7, "remind": True, "domains": [], "message": ""}


async def settings(cur: AsyncCursor) -> dict[str, Any]:
    await cur.execute("SELECT days, remind, domains, message FROM joining.settings")
    return await cur.fetchone() or dict(DEFAULTS)


async def save_settings(
    cur: AsyncCursor, tenant_id: str, row: dict[str, Any], now: datetime
) -> None:
    await cur.execute(
        "INSERT INTO joining.settings (tenant_id, days, remind, domains, message, updated_at)"
        " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id) DO UPDATE SET"
        " days = excluded.days, remind = excluded.remind, domains = excluded.domains,"
        " message = excluded.message, updated_at = excluded.updated_at",
        (tenant_id, row["days"], row["remind"], row["domains"], row["message"], now),
    )


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> bool:
    """False when an open invitation for the address is already there."""
    values = {k: Jsonb(v) if k == "details" else v for k, v in row.items()}
    await cur.execute(
        sql.SQL("INSERT INTO joining.invitations ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
            sql.SQL(", ").join(map(sql.Identifier, values)),
            sql.SQL(", ").join(map(sql.Placeholder, values)),
        ),
        values,
    )
    return cur.rowcount == 1


async def update(cur: AsyncCursor, invitation_id: str, fields: dict[str, Any]) -> None:
    parts = [sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields]
    await cur.execute(
        sql.SQL("UPDATE joining.invitations SET {} WHERE id = {}").format(
            sql.SQL(", ").join(parts), sql.Placeholder("_id")
        ),
        {**fields, "_id": invitation_id},
    )


async def get(
    cur: AsyncCursor, invitation_id: str, kinds: tuple[str, ...], *, lock: bool = False
) -> dict[str, Any] | None:
    await cur.execute(
        "SELECT * FROM joining.invitations WHERE id = %s AND kind = ANY(%s)"  # noqa: S608  (fixed text)
        + (" FOR UPDATE" if lock else ""),
        (invitation_id, list(kinds)),
    )
    return await cur.fetchone()


async def by_secret(
    cur: AsyncCursor, secret_hash: str, *, lock: bool = False
) -> dict[str, Any] | None:
    await cur.execute(
        "SELECT * FROM joining.invitations WHERE secret_hash = %s OR used_hash = %s"  # noqa: S608  (fixed text)
        + (" FOR UPDATE" if lock else ""),
        (secret_hash, secret_hash),
    )
    return await cur.fetchone()


async def open_ones(cur: AsyncCursor, now: datetime, kind: str) -> list[dict[str, Any]]:
    await cur.execute(
        "SELECT id, email, details, ends_at > %s AS live FROM joining.invitations"
        " WHERE state = ANY(%s) AND kind = %s",
        (now, list(OPEN), kind),
    )
    return list(await cur.fetchall())


async def emails_since(cur: AsyncCursor, since: datetime) -> int:
    await cur.execute(
        "SELECT count(*) AS n FROM joining.activity_log"
        " WHERE action IN ('send', 'send_again') AND at > %s",
        (since,),
    )
    return (await cur.fetchone())["n"]


async def companies_since(cur: AsyncCursor, user_id: str, since: datetime) -> int:
    await cur.execute(
        "SELECT count(*) AS n FROM joining.activity_log WHERE action IN ('send', 'send_again')"
        " AND entity_type = 'company_invitation' AND user_id = %s AND at > %s",
        (user_id, since),
    )
    return (await cur.fetchone())["n"]


async def page(
    cur: AsyncCursor,
    kinds: tuple[str, ...],
    now: datetime,
    *,
    state: str | None,
    kind: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """One page, newest first, how many match, and how many there are in each state."""
    params: dict[str, Any] = {
        "now": now,
        "kinds": [kind] if kind else list(kinds),
        "state": state,
        "limit": limit,
        "offset": offset,
    }
    where = "i.kind = ANY(%(kinds)s)"
    if search and search.strip():
        text = search.strip().lower()
        for mark in ("\\", "%", "_"):
            text = text.replace(mark, "\\" + mark)
        params["like"] = f"%{text}%"
        where += (
            " AND (i.email LIKE %(like)s OR lower(i.first_name || ' ' || i.last_name) LIKE %(like)s"
            " OR lower(coalesce(i.details->>'company_name', '')) LIKE %(like)s"
            " OR lower(i.invited_by_name) LIKE %(like)s)"
        )
    await cur.execute(
        f"SELECT {SHOWN} AS shown, count(*) AS n FROM joining.invitations i"  # noqa: S608  (fixed text)
        f" WHERE {where} GROUP BY 1",
        params,
    )
    counts = dict.fromkeys(STATES, 0) | {r["shown"]: r["n"] for r in await cur.fetchall()}
    await cur.execute(
        f"SELECT * FROM (SELECT i.*, {SHOWN} AS shown FROM joining.invitations i"  # noqa: S608  (fixed text)
        f" WHERE {where}) v WHERE %(state)s::text IS NULL OR v.shown = %(state)s"
        " ORDER BY v.created_at DESC, v.id LIMIT %(limit)s OFFSET %(offset)s",
        params,
    )
    rows = list(await cur.fetchall())
    return rows, counts[state] if state else sum(counts.values()), counts
