"""Sending one notification to its people (006 T24; FR-006-31, 33 to 37; BR-006-06, 07).

`Sender.deliver` takes the people a notification is for and its channels, and for each person:

- skips them when the notification is user controlled and they turned it off (FR-006-40);
- in-app: adds an item to their list and logs a delivery (recipient: the user id);
- email: skips an address that bounced or complained in the last 30 days (logged `skipped`),
  otherwise logs the delivery first and then sends, tagged with the delivery and tenant so SES
  events can update the log later; a failed send is logged `failed` with the reason.

Each distinct recipient gets one delivery per event, notification and channel: the unique index
`deliveries_once` refuses a second, so a repeated event or a second matching rule sends nothing
more (BR-006-07). The delivery row is written before the email goes out, so a send is never
lost from the log; if the transaction then rolls back, the queue retries and the address may get
the email twice, which is the at-least-once contract of the event backbone.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from getaudits_shared.ids import new_id
from getaudits_shared.mail import Email, EmailTransport
from psycopg import AsyncCursor

from getaudits_notifications.internal import Person
from getaudits_notifications.templates import Rendered

log = logging.getLogger("getaudits_notifications.send")

IN_APP = "in_app"
EMAIL = "email"


@dataclass(frozen=True)
class ItemText:
    """What the in-app list shows: a title, an optional line and the page it opens."""

    title: str
    body: str | None
    link: str | None


@dataclass(frozen=True)
class Notice:
    """One notification of one event, before it is split per person."""

    event_id: str
    key: str
    feature: str
    name: str
    channels: tuple[str, ...]
    item: ItemText | None
    email: Rendered | None
    user_controlled: bool = False


@dataclass
class Result:
    in_app: int = 0
    emails: int = 0
    skipped: int = 0
    failed: int = 0


def distinct(people: list[Person]) -> list[Person]:
    """Each user once and each address once, users first (BR-006-07)."""
    seen_users: set[str] = set()
    seen_addresses: set[str] = set()
    out: list[Person] = []
    for person in people:
        address = (person.email or "").strip().lower() or None
        if person.user_id:
            if person.user_id in seen_users:
                continue
            seen_users.add(person.user_id)
            if address in seen_addresses:
                address = None
        elif address is None or address in seen_addresses:
            continue
        if address:
            seen_addresses.add(address)
        out.append(Person(user_id=person.user_id, name=person.name, email=address))
    return out


class Sender:
    def __init__(self, mail: EmailTransport | None) -> None:
        self.mail = mail

    async def _turned_off(self, cur: AsyncCursor, key: str, user_ids: list[str]) -> set[str]:
        if not user_ids:
            return set()
        await cur.execute(
            "SELECT user_id FROM notifications.preferences"
            " WHERE key = %s AND off AND user_id = ANY(%s)",
            (key, user_ids),
        )
        return {r["user_id"] for r in await cur.fetchall()}

    async def _suppressed(self, cur: AsyncCursor, addresses: list[str], now: datetime) -> set[str]:
        if not addresses:
            return set()
        await cur.execute(
            "SELECT address FROM notifications.suppressions WHERE address = ANY(%s) AND until > %s",
            (addresses, now),
        )
        return {r["address"] for r in await cur.fetchall()}

    async def _log(
        self,
        cur: AsyncCursor,
        tenant_id: str,
        notice: Notice,
        *,
        channel: str,
        recipient: str,
        person: Person,
        status: str,
        reason: str | None,
        now: datetime,
    ) -> str | None:
        """Insert the delivery; None when this recipient already had it for the event."""
        delivery_id = new_id()
        await cur.execute(
            "INSERT INTO notifications.deliveries (tenant_id, id, key, feature, name, recipient,"
            " recipient_name, user_id, channel, status, reason, event_id, created_at, updated_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING RETURNING id",
            (
                tenant_id,
                delivery_id,
                notice.key,
                notice.feature,
                notice.name[:200],
                recipient,
                person.name[:200] if person.name else None,
                person.user_id,
                channel,
                status,
                reason,
                notice.event_id,
                now,
                now,
            ),
        )
        return delivery_id if await cur.fetchone() is not None else None

    async def deliver(
        self, cur: AsyncCursor, tenant_id: str, notice: Notice, people: list[Person], now: datetime
    ) -> Result:
        result = Result()
        people = distinct(people)
        off = (
            await self._turned_off(cur, notice.key, [p.user_id for p in people if p.user_id])
            if notice.user_controlled
            else set()
        )
        people = [p for p in people if p.user_id not in off]
        suppressed = (
            await self._suppressed(cur, [p.email for p in people if p.email], now)
            if EMAIL in notice.channels
            else set()
        )
        for person in people:
            if IN_APP in notice.channels and person.user_id and notice.item is not None:
                logged = await self._log(
                    cur,
                    tenant_id,
                    notice,
                    channel=IN_APP,
                    recipient=person.user_id,
                    person=person,
                    status="delivered",
                    reason=None,
                    now=now,
                )
                if logged:
                    await cur.execute(
                        "INSERT INTO notifications.items (tenant_id, id, user_id, key, title,"
                        " body, link, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                        (
                            tenant_id,
                            new_id(),
                            person.user_id,
                            notice.key,
                            notice.item.title[:300],
                            (notice.item.body or None) and notice.item.body[:2000],
                            notice.item.link,
                            now,
                        ),
                    )
                    result.in_app += 1
            if EMAIL in notice.channels and person.email and notice.email is not None:
                await self._email(
                    cur, tenant_id, notice, person, person.email in suppressed, now, result
                )
        return result

    async def _email(
        self,
        cur: AsyncCursor,
        tenant_id: str,
        notice: Notice,
        person: Person,
        suppressed: bool,
        now: datetime,
        result: Result,
    ) -> None:
        address = person.email or ""
        if suppressed:
            if await self._log(
                cur,
                tenant_id,
                notice,
                channel=EMAIL,
                recipient=address,
                person=person,
                status="skipped",
                reason="The address bounced or complained in the last 30 days",
                now=now,
            ):
                result.skipped += 1
            return
        if self.mail is None:
            if await self._log(
                cur,
                tenant_id,
                notice,
                channel=EMAIL,
                recipient=address,
                person=person,
                status="failed",
                reason="Email is not configured",
                now=now,
            ):
                result.failed += 1
            return
        delivery_id = await self._log(
            cur,
            tenant_id,
            notice,
            channel=EMAIL,
            recipient=address,
            person=person,
            status="sent",
            reason=None,
            now=now,
        )
        if delivery_id is None or notice.email is None:
            return
        try:
            provider_id = self.mail.send(
                Email(
                    to=address,
                    subject=notice.email.subject,
                    text=notice.email.text,
                    html=notice.email.html,
                    tags={"delivery_id": delivery_id, "tenant_id": tenant_id},
                )
            )
        except Exception as exc:  # the provider refused: logged, never retried by the queue
            log.warning("email %s failed: %s", delivery_id, type(exc).__name__)
            await cur.execute(
                "UPDATE notifications.deliveries SET status = 'failed', reason = %s,"
                " updated_at = %s WHERE id = %s",
                (f"The email could not be sent ({type(exc).__name__})", now, delivery_id),
            )
            result.failed += 1
            return
        if provider_id:
            await cur.execute(
                "UPDATE notifications.deliveries SET provider_id = %s WHERE id = %s",
                (provider_id[:200], delivery_id),
            )
        result.emails += 1
