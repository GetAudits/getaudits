"""What someone does with the link in their email (feature 033 T2; FR-033-02 to 04, 16; AC-033-02
to 04, 08, 13 to 15).

Nobody is signed in here. The link names a tenant and holds a secret; both must fit an invitation
of that tenant, or the answer is the same "not recognised" whatever was wrong. An address may try
ten times a minute. Only accepting uses the link up, so a mail scanner that opens it does no harm.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import Request
from getaudits_shared.activity import write_activity
from getaudits_shared.db import tenant_transaction
from getaudits_shared.edge import visitor_address
from getaudits_shared.errors import ApiError
from getaudits_shared.passwords import broken_rules, broken_text
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

from getaudits_joining import emails, repo
from getaudits_joining.access import Tools
from getaudits_joining.invite import entity, seen
from getaudits_joining.platform import Platform

log = logging.getLogger("getaudits_joining.join")
TRIES = 10
WINDOW_SECONDS = 60
JOIN = {"person": "join_person", "company": "join_company", "staff": "join_staff"}


@dataclass(frozen=True)
class Visitor:
    pool: AsyncConnectionPool
    platform: Platform
    tools: Tools
    request_id: str
    now: datetime


def not_recognised() -> ApiError:
    return ApiError(
        404, "not_recognised", "This link is not recognised. Check that you opened all of it."
    )


async def count_try(request: Request, visitor: Visitor) -> None:
    """429 after ten tries in a minute. Counted in the database, so every copy sees it."""
    address = visitor_address(request.headers, request.client.host if request.client else None)
    async with visitor.pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT joining.public_tries_add(%s, %s) AS tries",
            (visitor.tools.links.hash(address), WINDOW_SECONDS),
        )
        tries = (await cur.fetchone())["tries"]
    if tries > TRIES:
        raise ApiError(429, "too_many_tries", "Too many tries. Wait a minute and try again.")


def _state(row: dict[str, Any], now: datetime) -> str:
    return "expired" if row["state"] == "waiting" and row["ends_at"] <= now else row["state"]


async def _log(
    cur: AsyncCursor,
    visitor: Visitor,
    row: dict[str, Any],
    action: str,
    *,
    user_id: str | None = None,
    name: str | None = None,
    after: str = "waiting",
) -> None:
    await write_activity(
        cur,
        tenant_id=row["tenant_id"],
        user_id=user_id,
        user_name=name or row["email"],
        action=action,
        entity_type=entity(row["kind"]),
        entity_id=row["id"],
        before=None,
        after=seen(row, after),
        request_id=visitor.request_id,
        schema="joining",
    )


async def look(visitor: Visitor, link: str) -> dict[str, Any]:
    """What the invitation offers, or why it is over."""
    read = visitor.tools.links.read(link)
    if read is None:
        raise not_recognised()
    tenant_id, secret = read
    async with tenant_transaction(visitor.pool, tenant_id) as cur:
        row = await repo.by_secret(cur, secret)
        if row is None:
            raise not_recognised()
        state = _state(row, visitor.now)
        if state == "waiting" and row["opened_at"] is None:
            await repo.update(cur, row["id"], {"opened_at": visitor.now})
            await _log(cur, visitor, row, "open")
    return row | {"shown": state}


async def accept(
    visitor: Visitor, link: str, first_name: str, last_name: str, password: str
) -> dict[str, Any]:
    """Make the person, and for a company the company, with the password they chose. The row stays
    locked until the platform has answered, so a double click makes one person (AC-033-03). If the
    last step here is lost, pressing Join again gets the platform's same answer (AC-033-13)."""
    read = visitor.tools.links.read(link)
    if read is None:
        raise not_recognised()
    if broken := broken_rules(password):
        raise ApiError(422, "weak_password", broken_text(password), {"rules": broken})
    tenant_id, secret = read
    name = f"{first_name} {last_name}"
    async with tenant_transaction(visitor.pool, tenant_id) as cur:
        row = await repo.by_secret(cur, secret, lock=True)
        if row is None:
            raise not_recognised()
        state = _state(row, visitor.now)
        if state != "waiting":
            raise ApiError(409, state, "This invitation can no longer be used.")
        made = await _make(visitor, row, first_name, last_name, password)
        change = {
            "state": "accepted",
            "accepted_at": visitor.now,
            "updated_at": visitor.now,
            "used_hash": row["secret_hash"],
            "secret_hash": None,
            "first_name": first_name,
            "last_name": last_name,
        }
        await repo.update(cur, row["id"], change)
        # A company's Owner belongs to the new tenant, so only their name is kept here.
        joined_here = None if row["kind"] == "company" else made["user_id"]
        await _log(
            cur, visitor, row | change, "join", user_id=joined_here, name=name, after="accepted"
        )
    await _tell_inviter(visitor, row, name)
    return {"kind": row["kind"], "email": made["email"], "company_code": made["company_code"]}


async def _make(
    visitor: Visitor, row: dict[str, Any], first_name: str, last_name: str, password: str
) -> dict[str, Any]:
    details, tenant_id = row["details"], row["tenant_id"]
    common = {
        "invitation_id": row["id"],
        "email": row["email"],
        "first_name": first_name,
        "last_name": last_name,
        "password": password,
    }
    if row["kind"] == "company":
        # The company is made in its own new tenant, so whether the sender is still staff is asked
        # first, in theirs.
        await visitor.platform.call(
            "staff_invite",
            tenant_id,
            user_id=row["invited_by"],
            kind="company",
            trial_days=details["trial_days"],
        )
        return await visitor.platform.call(
            JOIN["company"],
            row["new_tenant_id"],
            new_tenant_id=row["new_tenant_id"],
            company_name=details["company_name"],
            trial_days=details["trial_days"],
            **common,
        )
    if row["kind"] == "staff":
        extra = {"role": details["role"]}
    else:
        keys = ("role_id", "licence_type", "location_ids", "user_id")
        extra = {k: details[k] for k in keys if details.get(k)}
    return await visitor.platform.call(
        JOIN[row["kind"]], tenant_id, invited_by=row["invited_by"], **common, **extra
    )


async def _tell_inviter(visitor: Visitor, row: dict[str, Any], name: str) -> None:
    mail, email = visitor.tools.mail, emails.joined(row, name)
    if mail is None or email is None:
        return
    try:
        await asyncio.to_thread(mail.send, email)
    except Exception as exc:
        # They have joined; a missing notice must not look like a failure to them.
        log.error("the inviter of %s was not told: %s", row["id"], type(exc).__name__)
