"""The emails about invitations (feature 033 T2; FR-033-01, 09). Plain words, one button.

Names and messages are typed by people, so they are escaped in the HTML part and kept to one line
in the subject. A message may not hold a web address, so an invitation cannot carry someone
else's link.
"""

from __future__ import annotations

import re
from datetime import datetime
from html import escape
from typing import Any

from getaudits_shared.mail import Email

STAFF_ROLES = {
    "support": "Support",
    "support_lead": "Support lead",
    "product_owner": "Product owner",
}
# Mail programs turn any "word.word" or number address into a link, whatever its end, so all of
# them count. "e.g." and "9.30" do not; a full stop with no space after it does.
_WEB = re.compile(
    r"(https?:|://|www\.|\b\d{1,3}(\.\d{1,3}){3}\b|\w[\w-]+\.(xn--[\w-]+|[^\W\d_]{2,})\b)", re.I
)


def has_web_address(text: str) -> bool:
    return _WEB.search(text) is not None


def _line(text: str) -> str:
    return " ".join(text.split())


def day(when: datetime) -> str:
    return f"{when.day} {when:%B %Y}"


def _page(title: str, paragraphs: list[str], button: tuple[str, str] | None, small: str) -> str:
    body = "".join(f'<p style="margin:0 0 16px">{p}</p>' for p in paragraphs)
    go = (
        f'<p style="margin:24px 0"><a href="{escape(button[1])}" style="background:#1a6bff;'
        "color:#ffffff;padding:14px 24px;border-radius:10px;text-decoration:none;"
        f'font-weight:bold;display:inline-block">{escape(button[0])}</a></p>'
        if button
        else ""
    )
    return (
        '<!doctype html><html lang="en"><body style="margin:0;background:#f3f5f9;padding:24px;'
        'font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:1.5;color:#0b1f3a">'
        '<div style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:14px;'
        'overflow:hidden"><div style="background:#0b1f3a;color:#ffffff;padding:18px 32px;'
        'font-weight:bold;font-size:18px">GetAudits</div><div style="padding:28px 32px">'
        f'<h1 style="font-size:24px;line-height:1.25;margin:0 0 16px">{escape(title)}</h1>'
        f'{body}{go}<p style="margin:0;color:#52607a;font-size:14px">{small}</p>'
        "</div></div></body></html>"
    )


def _asks(row: dict[str, Any]) -> tuple[str, str, str]:
    """Subject, title and the sentence that says what is offered."""
    who, details = _line(row["invited_by_name"]), row["details"]
    company = _line(row["company_name"])
    if row["kind"] == "company":
        name = _line(details["company_name"])
        return (
            f"Your GetAudits account for {name} is ready to start",
            f"Start {name} on GetAudits",
            f"{who} at GetAudits has invited you to start {name}, with you as its Owner. Your"
            f" {details['trial_days']} day trial begins when you accept.",
        )
    if row["kind"] == "staff":
        role = STAFF_ROLES[details["role"]]
        return (
            f"{who} invited you to the GetAudits team",
            "Join the GetAudits team",
            f"{who} has asked you to join GetAudits' own team as {role}. You will need an"
            " authenticator app on your phone for a second step at sign-in.",
        )
    if details.get("user_id"):
        said = f"{who} has sent you a link to choose your password for {company}."
    else:
        role = _line(details.get("role_name") or "")
        said = f"{who} has asked you to join {company}" + (f" as {role}." if role else ".")
    places = [_line(p) for p in details.get("location_names") or []]
    if places:
        more = len(places) - 3
        shown = ", ".join(places[:3]) + (f" and {more} more" if more > 0 else "")
        said += f" Your places: {shown}."
    return f"{who} invited you to {company}", f"Join {company} on GetAudits", said


def invitation(row: dict[str, Any], link: str, *, reminder: bool = False) -> Email:
    subject, title, said = _asks(row)
    if reminder:
        subject = f"Reminder: {subject}"
    hello = f"Hello {_line(row['first_name'])}," if row["first_name"] else "Hello,"
    until = f"The button works once, until {day(row['ends_at'])}, and only for {row['email']}."
    if reminder:
        until += " It replaces the one we sent before."
    never = "We will never ask for your password by email."
    ignore = "Not expecting this? You can ignore it, and nothing will be made for you."
    note = row["message"].strip()
    html = [escape(hello), escape(said)]
    if note:
        html.append(
            '<span style="display:block;background:#f3f5f9;border-radius:10px;padding:14px 18px">'
            + escape(note).replace("\n", "<br>")
            + "</span>"
        )
    text = [hello, said, *([f'"{note}"'] if note else []), f"Accept the invitation:\n{link}"]
    text += [until.replace("The button", "The link"), never, ignore, "GetAudits"]
    return Email(
        to=row["email"],
        subject=subject[:200],
        text="\n\n".join(text),
        html=_page(
            title,
            html,
            ("Accept the invitation", link),
            f"{escape(until)} {never}<br><br>{ignore}",
        ),
        tags={"kind": f"invite_{row['kind']}"},
    )


def joined(row: dict[str, Any], name: str) -> Email | None:
    """Tells the inviter who joined, so a forwarded invitation does not go unnoticed."""
    if not row["invited_by_email"]:
        return None
    where = row["details"]["company_name"] if row["kind"] == "company" else row["company_name"]
    said = f"{_line(name)} ({row['email']}) accepted your invitation and joined {_line(where)}."
    unsure = "If you do not know this person, archive them in Users or ask us for help."
    return Email(
        to=row["invited_by_email"],
        subject=f"{_line(name)} joined {_line(where)}"[:200],
        text="\n\n".join([f"Hello {_line(row['invited_by_name'])},", said, unsure, "GetAudits"]),
        html=_page("They have joined", [escape(said)], None, unsure),
        tags={"kind": "invite_joined"},
    )
