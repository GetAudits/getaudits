"""Choosing a new password by a link in an email (feature 034; FR-034-02 to 10; plan How it works).

`<site>/reset-password#<tenant id>.<secret>`. The part after `#` never leaves the browser until the
page sends it in a request body, so it is in no server log. The tenant id says where to look, so
nothing is searched across tenants. The secret is 32 random bytes, kept only as a keyed hash.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field
from html import escape
from typing import Any

from getaudits_shared.activity import write_activity
from getaudits_shared.db import tenant_transaction
from getaudits_shared.ids import new_id
from getaudits_shared.mail import Email
from psycopg_pool import AsyncConnectionPool

from getaudits_platform.context import ARCHIVED
from getaudits_platform.identity import IdentityProvider

LINK_MINUTES = 60
LINKS_AN_HOUR = 3
_LINK = re.compile(r"([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")


class LinkOverError(Exception):
    """The link is unknown, used or too old, or its person is archived. Nothing says which."""


@dataclass(frozen=True)
class ResetLinks:
    key: str = field(repr=False)
    origin: str

    def _hash(self, secret: str) -> str:
        # The key has other uses (021, 026); the prefix keeps their hashes apart.
        text = f"password-reset:{secret}"
        return hmac.new(self.key.encode(), text.encode(), hashlib.sha256).hexdigest()

    def new(self, tenant_id: str) -> tuple[str, str]:
        """A new link and the hash to store for it."""
        secret = secrets.token_urlsafe(32)
        link = f"{self.origin.rstrip('/')}/reset-password#{tenant_id}.{secret}"
        return link, self._hash(secret)

    def read(self, text: str) -> tuple[str, str]:
        """The tenant and the secret's hash."""
        found = _LINK.fullmatch(text.strip())
        if found is None:
            raise LinkOverError
        return found[1], self._hash(found[2])


async def make_link(
    pool: AsyncConnectionPool, identity: IdentityProvider, links: ResetLinks, email: str
) -> str | None:
    """A saved link for the person with this address, or None when no email should go out."""
    tenant_id = await asyncio.to_thread(identity.account_tenant, email=email)
    if not tenant_id:
        return None
    async with tenant_transaction(pool, tenant_id) as cur:
        # Held, so requests at the same moment are counted one after the other.
        await cur.execute(
            "SELECT id FROM platform.users WHERE lower(email) = %s AND status <> %s FOR UPDATE",
            (email, ARCHIVED),
        )
        user = await cur.fetchone()
        if user is None:
            return None
        await cur.execute(
            "SELECT count(*) AS sent FROM platform.password_resets"
            " WHERE user_id = %s AND requested_at > now() - interval '1 hour'",
            (user["id"],),
        )
        if (await cur.fetchone())["sent"] >= LINKS_AN_HOUR:
            return None
        link, secret_hash = links.new(tenant_id)
        await cur.execute(
            "INSERT INTO platform.password_resets (id, tenant_id, user_id, secret_hash, ends_at)"
            " VALUES (%s, %s, %s, %s, now() + make_interval(mins => %s))",
            (new_id(), tenant_id, user["id"], secret_hash, LINK_MINUTES),
        )
    return link


_PERSON = (
    "SELECT u.id, u.email FROM platform.password_resets r"
    " JOIN platform.users u ON u.tenant_id = r.tenant_id AND u.id = r.user_id"
    " WHERE r.secret_hash = %s AND r.used_at IS NULL AND r.ends_at > now()"
    " AND u.status <> %s"
)


async def _person(cur: Any, secret_hash: str) -> dict[str, Any]:
    await cur.execute(_PERSON, (secret_hash, ARCHIVED))
    person = await cur.fetchone()
    if person is None:
        raise LinkOverError
    return person


async def look(pool: AsyncConnectionPool, links: ResetLinks, link: str) -> str:
    """The address the link is for. Opening it changes nothing, so a mail scanner may."""
    tenant_id, secret_hash = links.read(link)
    async with tenant_transaction(pool, tenant_id) as cur:
        return (await _person(cur, secret_hash))["email"]


async def set_password(
    pool: AsyncConnectionPool,
    identity: IdentityProvider,
    links: ResetLinks,
    link: str,
    password: str,
    request_id: str,
) -> str:
    """Uses the link and returns the person's address. The caller has checked the rules."""
    tenant_id, secret_hash = links.read(link)
    async with tenant_transaction(pool, tenant_id) as cur:
        person = await _person(cur, secret_hash)
        # One at a time for a person: whoever waited here finds every link of theirs used.
        await cur.execute("SELECT 1 FROM platform.users WHERE id = %s FOR UPDATE", (person["id"],))
        person = await _person(cur, secret_hash)
        await cur.execute(
            "UPDATE platform.password_resets SET used_at = now()"
            " WHERE user_id = %s AND used_at IS NULL",
            (person["id"],),
        )
        await cur.execute(
            "UPDATE platform.user_sessions SET ended_at = now(), ended_by = user_id,"
            " end_reason = 'ended' WHERE user_id = %s AND ended_at IS NULL",
            (person["id"],),
        )
        ended = cur.rowcount
        await cur.execute(
            "UPDATE platform.users SET password_changed_at = now(), updated_at = now()"
            " WHERE id = %s",
            (person["id"],),
        )
        await write_activity(
            cur,
            tenant_id=tenant_id,
            user_id=person["id"],
            action="reset_password",
            entity_type="user",
            entity_id=person["id"],
            before=None,
            after={"sessions_ended": ended},
            request_id=request_id,
        )
        # Last, because it cannot be rolled back: if it fails, nothing above is kept.
        await asyncio.to_thread(identity.set_password, email=person["email"], password=password)
    return person["email"]


def _page(title: str, paragraphs: list[str], button: tuple[str, str]) -> str:
    said = "".join(f'<p style="margin:0 0 16px">{escape(p)}</p>' for p in paragraphs)
    return (
        '<!doctype html><html lang="en"><body style="margin:0;background:#f3f5f9;padding:24px;'
        'font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:1.5;color:#0b1f3a">'
        '<div style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:14px;'
        'padding:28px 32px">'
        f'<h1 style="font-size:24px;line-height:1.25;margin:0 0 16px">{escape(title)}</h1>{said}'
        f'<p style="margin:24px 0 0"><a href="{escape(button[1])}" style="background:#1a6bff;'
        "color:#ffffff;padding:14px 24px;border-radius:10px;text-decoration:none;"
        f'font-weight:bold;display:inline-block">{escape(button[0])}</a></p>'
        "</div></body></html>"
    )


def link_email(to: str, link: str) -> Email:
    said = [
        "Someone, probably you, asked to choose a new password for GetAudits.",
        "The link works once, for one hour. We will never ask for your password by email.",
        "Not you? You can ignore this email. Your password stays as it is.",
    ]
    return Email(
        to=to,
        subject="Choose a new GetAudits password",
        text="\n\n".join([said[0], f"Choose a new password:\n{link}", *said[1:], "GetAudits"]),
        html=_page("Choose a new password", said, ("Choose a new password", link)),
        tags={"kind": "password_reset"},
    )


def changed_email(to: str, origin: str) -> Email:
    again = f"{origin.rstrip('/')}/forgot-password"
    said = [
        "Your GetAudits password was just changed, and you were signed out on every device.",
        "If that was you, there is nothing to do.",
        "If it was not, someone else may be able to read your email. Change your email password"
        " first, then choose a new GetAudits password and tell your administrator.",
    ]
    return Email(
        to=to,
        subject="Your GetAudits password was changed",
        text="\n\n".join([*said, f"Choose a new password:\n{again}", "GetAudits"]),
        html=_page("Your password was changed", said, ("Choose a new password", again)),
        tags={"kind": "password_changed"},
    )
