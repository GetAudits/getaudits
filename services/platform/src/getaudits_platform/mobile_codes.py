"""Mobile codes: issue and check (feature 009 T29; FR-009-36; plan A17).

A code is six random digits, valid for five minutes, kept only as a keyed hash. A number gets at
most five codes an hour, and a code takes at most five answers. The newest live code for a user and
purpose is the one that counts; issuing a new one ends the older ones. A right sign-in code is
swapped for a one-time proof (32 hex characters, one minute) that the platform hands to Cognito
and Cognito's verify trigger redeems (plan A17), so only the platform can finish a code sign-in.
Rows are updated, never deleted (Article 4). All of it runs in the tenant's transaction, so
row-level security keeps each tenant's codes apart. Callers commit a wrong answer before refusing,
so every answer counts.
"""

import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from typing import Literal

from getaudits_shared.ids import new_id
from psycopg import AsyncCursor

Purpose = Literal["verify", "sign_in", "proof"]

CODE_LIFETIME = timedelta(minutes=5)
CODES_PER_HOUR = 5
ANSWERS_PER_CODE = 5
PROOF_LIFETIME = timedelta(minutes=1)
E164 = re.compile(r"\+[1-9][0-9]{6,15}")


class TooManyCodesError(Exception):
    """The number has had its five codes this hour."""


def e164(country_code: str | None, phone: str | None) -> str | None:
    """`+91` and `98765 43210` give `+919876543210`; anything else gives None."""
    if not country_code or not phone:
        return None
    number = country_code + re.sub(r"\D", "", phone)
    return number if E164.fullmatch(number) else None


def _hash(code_id: str, code: str) -> str:
    return hmac.new(code_id.encode(), code.encode(), hashlib.sha256).hexdigest()


async def issue(
    cur: AsyncCursor, *, tenant_id: str, user_id: str, purpose: Purpose, phone: str
) -> str:
    """Record a new code for the user and return it (TooManyCodesError past the hourly limit)."""
    # One code at a time per user: the lock makes the count below hold until commit.
    await cur.execute("SELECT id FROM platform.users WHERE id = %s FOR UPDATE", (user_id,))
    await cur.execute(
        "SELECT count(*) AS n FROM platform.mobile_codes"
        " WHERE phone = %s AND purpose <> 'proof' AND created_at > now() - interval '1 hour'",
        (phone,),
    )
    row = await cur.fetchone()
    if row is not None and row["n"] >= CODES_PER_HOUR:
        raise TooManyCodesError
    await cur.execute(
        "UPDATE platform.mobile_codes SET used_at = now()"
        " WHERE user_id = %s AND purpose = %s AND used_at IS NULL",
        (user_id, purpose),
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    await _insert(
        cur,
        tenant_id=tenant_id,
        user_id=user_id,
        purpose=purpose,
        phone=phone,
        secret=code,
        lifetime=CODE_LIFETIME,
    )
    return code


async def _insert(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    user_id: str,
    purpose: Purpose,
    phone: str,
    secret: str,
    lifetime: timedelta,
) -> None:
    code_id = new_id()
    await cur.execute(
        "INSERT INTO platform.mobile_codes"
        " (tenant_id, id, user_id, purpose, phone, code_hash, expires_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, now() + %s)",
        (tenant_id, code_id, user_id, purpose, phone, _hash(code_id, secret), lifetime),
    )


async def check(cur: AsyncCursor, *, user_id: str, purpose: Purpose, answer: str) -> str | None:
    """The number the code went to when `answer` is the user's live code, else None.

    Every answer counts towards the code's five; a right answer uses the code up. A proof is
    checked the same way with its own shape and one answer.
    """
    shape = r"[0-9a-f]{32}" if purpose == "proof" else r"[0-9]{6}"
    limit = 1 if purpose == "proof" else ANSWERS_PER_CODE
    await cur.execute(
        "SELECT id, phone, code_hash FROM platform.mobile_codes"
        " WHERE user_id = %s AND purpose = %s AND used_at IS NULL AND expires_at > now()"
        " AND attempts < %s ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
        (user_id, purpose, limit),
    )
    row = await cur.fetchone()
    if row is None:
        return None
    right = bool(re.fullmatch(shape, answer)) and hmac.compare_digest(
        row["code_hash"], _hash(row["id"], answer)
    )
    await cur.execute(
        "UPDATE platform.mobile_codes SET attempts = attempts + 1,"
        " used_at = CASE WHEN %s THEN now() ELSE used_at END WHERE id = %s",
        (right, row["id"]),
    )
    return row["phone"] if right else None


async def prove(cur: AsyncCursor, *, tenant_id: str, user_id: str, answer: str) -> str | None:
    """A one-time proof when `answer` is the user's live sign-in code, else None."""
    phone = await check(cur, user_id=user_id, purpose="sign_in", answer=answer)
    if phone is None:
        return None
    proof = secrets.token_hex(16)
    await _insert(
        cur,
        tenant_id=tenant_id,
        user_id=user_id,
        purpose="proof",
        phone=phone,
        secret=proof,
        lifetime=PROOF_LIFETIME,
    )
    return proof
