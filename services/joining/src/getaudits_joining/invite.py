"""Sending, sending again, confirming and withdrawing invitations (feature 033 T2; FR-033-01, 05
to 07, 09 to 11, 14, 18).

Every rule about access is asked of the platform for the person who presses the button, each time
a link is made: a link signs someone in with the access it offers, so nobody can make one that
offers more than they may give (FR-033-07). The invitation is saved first and emailed after. If an
email cannot be sent, the invitation stays without `sent_at` and can be sent again.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now
from psycopg import AsyncCursor

from getaudits_joining import emails, repo
from getaudits_joining.access import Caller

log = logging.getLogger("getaudits_joining.invite")
PERSON = ("person",)
STAFF = ("company", "staff")
# Emails one organisation may send in a day, and company invitations one member of staff may.
EMAILS_A_DAY = 500
COMPANIES_A_DAY = 20
SENDING = 8  # emails on their way at the same time
OURS = "GetAudits"


def entity(kind: str) -> str:
    return "invitation" if kind == "person" else f"{kind}_invitation"


def seen(row: dict[str, Any], state: str) -> dict[str, Any]:
    """What the log keeps of an invitation: never the link or its hash."""
    return {
        "reference": row["email"],
        "state": state,
        "endsAt": row["ends_at"].isoformat(),
        **{k: v for k, v in row["details"].items() if k in ("role_name", "role", "trial_days")},
    }


def refuse_web_address(message: str) -> None:
    if emails.has_web_address(message):
        raise ApiError(
            422,
            "message_link",
            "Leave web addresses out of the message, and put a space after each full stop.",
        )


async def _within_limit(cur: AsyncCursor, caller: Caller, more: int, kind: str) -> None:
    since = utc_now() - timedelta(days=1)  # the log's own clock
    companies = await repo.companies_since(cur, caller.user_id, since) if kind == "company" else 0
    if kind == "company" and companies + more > COMPANIES_A_DAY:
        raise ApiError(429, "daily_limit", f"You can invite {COMPANIES_A_DAY} companies in a day.")
    if await repo.emails_since(cur, since) + more > EMAILS_A_DAY:
        raise ApiError(429, "daily_limit", "Too many invitations in one day. Try again tomorrow.")


async def send_emails(caller: Caller, made: list[tuple[dict[str, Any], str]]) -> set[str]:
    """Email each invitation; the ids of those that went. Runs after they are saved."""
    mail = caller.tools.mail
    if mail is None or not made:
        return set()
    room = asyncio.Semaphore(SENDING)

    async def one(row: dict[str, Any], link: str) -> str | None:
        async with room:
            try:
                await asyncio.to_thread(mail.send, emails.invitation(row, link))
            except Exception as exc:
                # The kind of failure only: the error may repeat the address or the link.
                log.error("invitation %s was not sent: %s", row["id"], type(exc).__name__)
                return None
            return row["id"]

    sent = {i for i in await asyncio.gather(*(one(*m) for m in made)) if i}
    if sent:
        async with tenant_transaction(caller.pool, caller.tenant_id) as cur:
            await cur.execute(
                "UPDATE joining.invitations SET sent_at = %s WHERE id::text = ANY(%s)",
                (caller.now, sorted(sent)),
            )
    return sent


def _new_row(
    caller: Caller, kind: str, email: str, details: dict[str, Any], days: int, **more: Any
) -> dict[str, Any]:
    return {
        "tenant_id": caller.tenant_id,
        "id": new_id(),
        "kind": kind,
        "email": email,
        "details": details,
        "invited_by": caller.user_id,
        "created_at": caller.now,
        "updated_at": caller.now,
        "ends_at": caller.now + timedelta(days=days),
        **more,
    }


def _person_question(person: dict[str, Any]) -> dict[str, Any]:
    if person.get("user_id"):
        return {"user_id": person["user_id"]}
    return {k: person.get(k) for k in ("email", "role_id", "licence_type", "location_ids")}


def _waiting(rows: list[dict[str, Any]], *, leave_out: str | None = None) -> dict[str, int]:
    """Licences promised by open invitations. Someone invited the old way already has theirs."""
    counts: dict[str, int] = {}
    for row in rows:
        tier = row["details"].get("licence_type")
        if row["live"] and row["id"] != leave_out and tier and not row["details"].get("user_id"):
            counts[tier] = counts.get(tier, 0) + 1
    return counts


async def people(
    caller: Caller, asked: list[dict[str, Any]], message: str | None, *, send: bool
) -> list[dict[str, Any]]:
    """Check each person, and send to those who may be invited when `send` is set. One answer
    each, in order, with a code and words when they cannot be invited (FR-033-05)."""
    if message is not None:
        refuse_web_address(message)
    async with caller.tx() as cur:
        settings = await repo.settings(cur)
        waiting = await repo.open_ones(cur, caller.now, "person")
    answer = await caller.ask(
        "may_invite", people=[_person_question(p) for p in asked], waiting=_waiting(waiting)
    )
    has_open = {w["email"] for w in waiting if w["live"]}
    domains = set(settings["domains"])
    results = answer["people"]
    for found in results:
        if found["code"]:
            continue
        if found["email"] in has_open:
            found["code"] = "already_invited"
            found["message"] = "An invitation is waiting. Send it again from Invitations."
        elif domains and found["email"].rpartition("@")[2] not in domains:
            found["code"] = "domain"
            found["message"] = "Your organisation does not invite addresses from there."
    if not send:
        return results
    made: list[tuple[dict[str, Any], str]] = []
    note = settings["message"] if message is None else message
    async with caller.tx() as cur:
        await _within_limit(cur, caller, sum(not r["code"] for r in results), "person")
        for person, found in zip(asked, results, strict=True):
            if found["code"]:
                continue
            known = found if person.get("user_id") else person
            link, secret = caller.tools.links.new(caller.tenant_id)
            row = _new_row(
                caller,
                "person",
                found["email"],
                {
                    "role_id": known.get("role_id"),
                    "role_name": found["role_name"],
                    "licence_type": known["licence_type"],
                    "location_ids": known.get("location_ids") or [],
                    "location_names": found["location_names"],
                    **({"user_id": person["user_id"]} if person.get("user_id") else {}),
                },
                settings["days"],
                first_name=(known.get("first_name") or "")[:60],
                last_name=(known.get("last_name") or "")[:60],
                company_name=answer["company"],
                message=note,
                invited_by_name=answer["inviter"]["name"],
                invited_by_email=answer["inviter"]["email"],
                state="waiting",
                secret_hash=secret,
            )
            if await _save(cur, caller, row):
                found["id"] = row["id"]
                made.append((row, link))
            else:
                found["code"] = "already_invited"
                found["message"] = "An invitation is waiting. Send it again from Invitations."
    sent = await send_emails(caller, made)
    for found in results:
        if found.get("id"):
            found["sent"] = found["id"] in sent
    return results


async def _save(cur: AsyncCursor, caller: Caller, row: dict[str, Any]) -> bool:
    """Save a new invitation. One that ran out for the same address makes way for it."""
    await cur.execute(
        "UPDATE joining.invitations SET state = 'withdrawn', used_hash = secret_hash,"
        " secret_hash = NULL, updated_at = %(now)s WHERE kind = %(kind)s AND email = %(email)s"
        " AND state IN ('to_confirm', 'waiting') AND ends_at <= %(now)s",
        {"now": caller.now, "kind": row["kind"], "email": row["email"]},
    )
    if not await repo.insert(cur, row):
        return False
    action = "ask_to_confirm" if row["state"] == "to_confirm" else "send"
    await caller.log(cur, action, row["id"], None, seen(row, row["state"]), entity(row["kind"]))
    return True


async def by_staff(
    caller: Caller,
    kind: str,
    email: str,
    details: dict[str, Any],
    message: str,
    first_name: str,
    last_name: str,
) -> tuple[dict[str, Any], bool]:
    """Staff invite a company or a colleague. The invitation and whether its email went."""
    refuse_web_address(message)
    question = {k: details[k] for k in ("trial_days", "role") if k in details}
    me = await caller.ask("staff_invite", kind=kind, email=email, **question)
    # With two or more product owners, another must agree to a new one (FR-033-18).
    confirm = details.get("role") == "product_owner" and me["product_owners"] >= 2
    link, secret = caller.tools.links.new(caller.tenant_id)
    async with caller.tx() as cur:
        settings = await repo.settings(cur)
        await _within_limit(cur, caller, 1, kind)
        row = _new_row(
            caller,
            kind,
            email,
            details,
            settings["days"],
            first_name=first_name,
            last_name=last_name,
            company_name=OURS,
            message=message,
            invited_by_name=me["name"],
            invited_by_email=me["email"],
            state="to_confirm" if confirm else "waiting",
            secret_hash=None if confirm else secret,
            new_tenant_id=new_id() if kind == "company" else None,
        )
        if not await _save(cur, caller, row):
            raise ApiError(
                409, "already_invited", "An invitation is waiting. Send it again from the list."
            )
        # Last: the staff log is the platform's, so a failure there keeps nothing here either.
        said = "Asked another product owner to confirm" if confirm else "Invited"
        await _staff_note(caller, row, said)
    sent = set() if confirm else await send_emails(caller, [(row, link)])
    return row, row["id"] in sent


def _named(row: dict[str, Any]) -> str:
    details = row["details"]
    if row["kind"] == "company":
        return f"{row['email']} to start {details['company_name']}"
    return f"{row['email']} as {emails.STAFF_ROLES[details['role']]}"


async def _staff_note(caller: Caller, row: dict[str, Any], said: str) -> None:
    """Asks again whether this member of staff may do this, and adds it to the staff log."""
    question = {k: row["details"][k] for k in ("trial_days", "role") if k in row["details"]}
    await caller.ask(
        "staff_invite", kind=row["kind"], note=f"{said}: {_named(row)}"[:300], **question
    )


async def _open(
    cur: AsyncCursor, caller: Caller, invitation_id: str, kinds: tuple[str, ...]
) -> dict[str, Any]:
    row = await repo.get(cur, invitation_id, kinds, lock=True)
    if row is None:
        raise ApiError(404, "not_found", "Invitation not found")
    if row["state"] == "accepted":
        raise ApiError(409, "already_joined", "This person has already joined.")
    if row["state"] == "withdrawn":
        raise ApiError(409, "withdrawn", "This invitation was withdrawn. Send a new one.")
    return row


async def renew(
    caller: Caller, invitation_id: str, kinds: tuple[str, ...], *, send: bool
) -> tuple[dict[str, Any], str, bool]:
    """A new link that ends the old one, emailed or handed over (FR-033-06; AC-033-05)."""
    link, secret = caller.tools.links.new(caller.tenant_id)
    async with caller.tx() as cur:
        row = await _open(cur, caller, invitation_id, kinds)
        if row["state"] == "to_confirm":
            raise ApiError(409, "to_confirm", "Another product owner must confirm this first.")
        settings = await repo.settings(cur)
        await _within_limit(cur, caller, 1, row["kind"])
        change: dict[str, Any] = {
            "secret_hash": secret,
            "ends_at": caller.now + timedelta(days=settings["days"]),
            "updated_at": caller.now,
            "sent_at": None,
            "opened_at": None,
            "reminded_at": None,
        }
        if row["kind"] == "person":
            me = await _may_give(cur, caller, row)
            change |= {
                "invited_by": caller.user_id,
                "invited_by_name": me["name"],
                "invited_by_email": me["email"],
            }
        before = seen(row, row["state"])
        row = row | change
        await repo.update(cur, row["id"], change)
        action = "send_again" if send else "copy_link"
        await caller.log(cur, action, row["id"], before, seen(row, "waiting"), entity(row["kind"]))
        if row["kind"] != "person":
            await _staff_note(caller, row, "Invited again" if send else "Copied the link for")
    sent = await send_emails(caller, [(row, link)]) if send else set()
    return row, link, row["id"] in sent


async def _may_give(cur: AsyncCursor, caller: Caller, row: dict[str, Any]) -> dict[str, Any]:
    """This caller could send this invitation themselves today."""
    others = await repo.open_ones(cur, caller.now, "person")
    asked = _person_question({"email": row["email"], **row["details"]})
    answer = await caller.ask(
        "may_invite", people=[asked], waiting=_waiting(others, leave_out=row["id"])
    )
    found = answer["people"][0]
    if found["code"]:
        raise ApiError(409, found["code"], found["message"])
    return answer["inviter"]


async def withdraw(caller: Caller, invitation_id: str, kinds: tuple[str, ...]) -> dict[str, Any]:
    async with caller.tx() as cur:
        row = await _open(cur, caller, invitation_id, kinds)
        change = {
            "state": "withdrawn",
            "used_hash": row["secret_hash"],
            "secret_hash": None,
            "updated_at": caller.now,
        }
        await repo.update(cur, row["id"], change)
        await caller.log(
            cur,
            "withdraw",
            row["id"],
            seen(row, row["state"]),
            seen(row, "withdrawn"),
            entity(row["kind"]),
        )
        if row["kind"] == "staff":
            await _staff_note(caller, row, "Withdrew the invitation of")
        elif row["kind"] == "company":
            # Any member of staff may withdraw one, however long its trial.
            await caller.ask("staff_invite", note=f"Withdrew the invitation of {_named(row)}"[:300])
        return row | change


async def confirm(caller: Caller, invitation_id: str) -> tuple[dict[str, Any], bool]:
    """A second product owner agrees to a new one; only then is it sent (AC-033-17)."""
    link, secret = caller.tools.links.new(caller.tenant_id)
    async with caller.tx() as cur:
        row = await _open(cur, caller, invitation_id, ("staff",))
        if row["state"] != "to_confirm":
            raise ApiError(409, "confirmed", "This invitation is already confirmed.")
        if row["invited_by"] == caller.user_id:
            raise ApiError(403, "own_invitation", "Another product owner must confirm this.")
        settings = await repo.settings(cur)
        change = {
            "state": "waiting",
            "confirmed_by": caller.user_id,
            "secret_hash": secret,
            "ends_at": caller.now + timedelta(days=settings["days"]),
            "updated_at": caller.now,
        }
        before = seen(row, "to_confirm")
        row = row | change
        await repo.update(cur, row["id"], change)
        await caller.log(cur, "send", row["id"], before, seen(row, "waiting"), entity(row["kind"]))
        await _staff_note(caller, row, "Confirmed")
    sent = await send_emails(caller, [(row, link)])
    return row, row["id"] in sent
