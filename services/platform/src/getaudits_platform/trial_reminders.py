"""Emails before a free trial ends (feature 022 T5; FR-022-05; AC-022-04).

A daily EventBridge rule runs this app. `platform.trials_ending` returns the ids of tenants whose
trial ends soon or ended in the last days; for each, inside that tenant's own transaction, the
Owner gets the email due today: 4 days before the end, 1 day before, and on the day it ends. A
row in `platform.trial_reminders` marks each kind, so running twice sends once. When the email
cannot be sent the row is rolled back and the next run tries again; the text always says the real
number of days left. A tenant that has chosen a plan is no longer on a trial and gets nothing.

    uvicorn getaudits_platform.trial_reminders:app   GETAUDITS_DATABASE_URL, GETAUDITS_SES_SENDER
                                                     (or GETAUDITS_MAIL_FILE locally) and
                                                     GETAUDITS_PUBLIC_ORIGIN from the environment
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from typing import Any, Literal

from fastapi import FastAPI
from getaudits_shared.activity import write_activity
from getaudits_shared.mail import Email, EmailTransport, transport_from_env
from getaudits_shared.sweeper import Sweep, create_sweeper_app
from psycopg import AsyncCursor

from getaudits_platform.billing import TRIAL, day_text
from getaudits_platform.repo.users import ARCHIVED

log = logging.getLogger(__name__)
Kind = Literal["four_days", "one_day", "ended"]
# A trial that ended longer ago than this gets no "ends today" email.
LATE_DAYS = 2


def due_kind(expires_at: datetime, now: datetime) -> Kind | None:
    """The reminder due on `now`'s day, by whole calendar days (UTC) to the end."""
    days = (expires_at.date() - now.date()).days
    if days > 4 or days < -LATE_DAYS:
        return None
    if days > 1:
        return "four_days"
    return "one_day" if days == 1 else "ended"


def message(
    kind: Kind, *, to: str, name: str, expires_at: datetime, now: datetime, day: str, origin: str
) -> Email:
    left = (expires_at.date() - now.date()).days
    if left > 1:
        subject = f"Your GetAudits free trial ends in {left} days"
        first = f"Your free trial ends on {day}, in {left} days."
    elif left == 1:
        subject = "Your GetAudits free trial ends tomorrow"
        first = f"Your free trial ends tomorrow, {day}."
    elif now < expires_at:
        subject = "Your GetAudits free trial ends today"
        first = f"Your free trial ends today, {day}."
    else:
        subject = "Your GetAudits free trial has ended"
        first = f"Your free trial ended on {day}."
    text = "\n\n".join(
        [
            f"Hello {name},",
            first,
            "After it ends, your account is read only: everyone can still sign in and read your"
            " checklists, audits and reports, and nothing is deleted. To keep working, choose a"
            " plan:",
            f"{origin.rstrip('/')}/configuration/billing",
            "GetAudits",
        ]
    )
    return Email(to=to, subject=subject, text=text, tags={"kind": f"trial_{kind}"})


async def trials_ending(cur: AsyncCursor, now: datetime) -> list[str]:
    await cur.execute("SELECT platform.trials_ending(%s) AS tenant", (now,))
    return [row["tenant"] for row in await cur.fetchall()]


def make_sweep(mail: EmailTransport | None, origin: str) -> Sweep:
    async def sweep(cur: AsyncCursor, now: datetime) -> int:
        if mail is None or not origin:
            log.warning("trial reminders are off: no email sender or public address is set")
            return 0
        await cur.execute(
            "SELECT tenant_id, expires_at, updated_at FROM platform.tenant_plans WHERE source = %s",
            (TRIAL,),
        )
        plan = await cur.fetchone()
        kind = due_kind(plan["expires_at"], now) if plan and plan["expires_at"] else None
        if kind is None:
            return 0
        await cur.execute(
            "SELECT email, name FROM platform.users WHERE is_owner"
            " AND status <> %s AND email IS NOT NULL ORDER BY created_at LIMIT 1",
            (ARCHIVED,),
        )
        owner = await cur.fetchone()
        if owner is None:
            return 0
        await cur.execute(
            "INSERT INTO platform.trial_reminders (tenant_id, kind, sent_at) VALUES (%s, %s, %s)"
            # A trial made longer after the last email gets it again, with the new date (027).
            " ON CONFLICT (tenant_id, kind) DO UPDATE SET sent_at = excluded.sent_at"
            " WHERE trial_reminders.sent_at < %s RETURNING kind",
            (plan["tenant_id"], kind, now, plan["updated_at"]),
        )
        if await cur.fetchone() is None:
            return 0
        await cur.execute("SELECT date_format FROM platform.governance_settings")
        chosen = await cur.fetchone()
        await write_activity(
            cur,
            tenant_id=plan["tenant_id"],
            user_id=None,
            action="trial_reminder",
            entity_type="tenant_plan",
            entity_id=plan["tenant_id"],
            before=None,
            after={"kind": kind, "expiresAt": plan["expires_at"].isoformat()},
            request_id=f"trial-{kind}",
            user_name="GetAudits",
        )
        email = message(
            kind,
            to=owner["email"],
            name=owner["name"],
            expires_at=plan["expires_at"],
            now=now,
            day=day_text(plan["expires_at"], chosen["date_format"] if chosen else ""),
            origin=origin,
        )
        await asyncio.to_thread(mail.send, email)
        return 1

    return sweep


def create_reminders_app(mail: EmailTransport | None, origin: str, **kwargs: Any) -> FastAPI:
    return create_sweeper_app("trial reminders", trials_ending, make_sweep(mail, origin), **kwargs)


app = create_reminders_app(transport_from_env(), os.environ.get("GETAUDITS_PUBLIC_ORIGIN", ""))
