"""Support command for template requests (feature 008 T3; FR-008-17; plan A6). No screen.

Support works one tenant at a time, inside that tenant's row security:

    GETAUDITS_SUPPORT_DATABASE_URL=postgresql://... python -m getaudits_forms.support \\
        list --tenant TENANT_ID
    ... show --tenant TENANT_ID --ref REQ-000001
    ... set-status --tenant TENANT_ID --ref REQ-000001 --status done --reply "Added."

The same commands run as a one-off operation of the forms migration function
(`{"op": "support", "command": "list", "tenant": "...", ...}`), which holds the owner connection.
A status change writes one activity log row with no user and request id "support", and emails
the requester when they left an address.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from typing import Any, Protocol

import psycopg
from getaudits_shared.ids import new_id
from getaudits_shared.mail import Email
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

log = logging.getLogger("getaudits_forms.support")
ACTOR = "support"
STATUSES = {
    "received": "Received",
    "in_progress": "In progress",
    "done": "Done",
    "declined": "Declined",
}
_TENANT = re.compile(r"^[0-9a-f]{32}$")
_REF = re.compile(r"^REQ-(\d{6})$")
_COLS = sql.SQL(", ").join(
    sql.Identifier(c)
    for c in (
        "id",
        "number",
        "kind",
        "status",
        "industry",
        "name",
        "notes",
        "reply",
        "file_name",
        # Support fetches a Build it for me file from the requests bucket by this key (T11).
        "content_type",
        "size",
        "storage_key",
        "requester_name",
        "requester_email",
        "created_at",
        "updated_at",
    )
)


class SupportError(Exception):
    pass


class Mailer(Protocol):
    def send(self, email: Email) -> None: ...


def _number(ref: str) -> int:
    match = _REF.match(ref)
    if not match:
        raise SupportError("Reference must look like REQ-000001")
    return int(match.group(1))


def _begin(conn: psycopg.Connection, tenant_id: str) -> None:
    if not _TENANT.match(tenant_id):
        raise SupportError("Tenant must be a 32-character lowercase hex id")
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def _shape(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["reference"] = f"REQ-{row['number']:06d}"
    for key in ("created_at", "updated_at"):
        out[key] = row[key].isoformat()
    return out


def list_requests(conninfo: str, tenant_id: str) -> list[dict[str, Any]]:
    with psycopg.connect(conninfo, row_factory=dict_row) as conn, conn.transaction():
        _begin(conn, tenant_id)
        # Filter by tenant explicitly too: a local superuser is not subject to row security.
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM forms.template_requests WHERE tenant_id = %s ORDER BY number DESC"
            ).format(_COLS),
            (tenant_id,),
        ).fetchall()
    return [_shape(r) for r in rows]


def show_request(conninfo: str, tenant_id: str, ref: str) -> dict[str, Any]:
    number = _number(ref)
    with psycopg.connect(conninfo, row_factory=dict_row) as conn, conn.transaction():
        _begin(conn, tenant_id)
        row = conn.execute(
            sql.SQL(
                "SELECT {} FROM forms.template_requests WHERE tenant_id = %s AND number = %s"
            ).format(_COLS),
            (tenant_id, number),
        ).fetchone()
    if row is None:
        raise SupportError(f"No request {ref} for this tenant")
    return _shape(row)


def set_status(
    conninfo: str,
    tenant_id: str,
    ref: str,
    status: str,
    reply: str | None,
    *,
    mail: Mailer | None,
) -> dict[str, Any]:
    if status not in STATUSES:
        raise SupportError(f"Status must be one of {', '.join(STATUSES)}")
    if reply is not None and len(reply) > 2000:
        raise SupportError("Reply must be 2000 characters or fewer")
    number = _number(ref)
    with psycopg.connect(conninfo, row_factory=dict_row) as conn, conn.transaction():
        _begin(conn, tenant_id)
        before = conn.execute(
            "SELECT id, status, reply FROM forms.template_requests"
            " WHERE tenant_id = %s AND number = %s FOR UPDATE",
            (tenant_id, number),
        ).fetchone()
        if before is None:
            raise SupportError(f"No request {ref} for this tenant")
        row = conn.execute(
            sql.SQL(
                "UPDATE forms.template_requests SET status = %s, reply = %s, updated_at = now()"
                " WHERE id = %s RETURNING {}"
            ).format(_COLS),
            (status, reply, before["id"]),
        ).fetchone()
        conn.execute(
            "INSERT INTO forms.activity_log (id, tenant_id, user_id, action, entity_type,"
            " entity_id, before, after, request_id)"
            " VALUES (%s, %s, NULL, 'request_status', 'template_request', %s, %s, %s, %s)",
            (
                new_id(),
                tenant_id,
                before["id"],
                Jsonb({"status": before["status"], "reply": before["reply"]}),
                Jsonb({"status": status, "reply": reply}),
                ACTOR,
            ),
        )
    out = _shape(row)
    if mail is not None and row["requester_email"]:
        lines = [
            f"Your template request {out['reference']} is now: {STATUSES[status]}.",
        ]
        if reply:
            lines += ["", reply]
        lines += ["", "You can see all your requests under Template library, My requests."]
        try:
            mail.send(
                Email(
                    to=row["requester_email"],
                    subject=f"GetAudits template request {out['reference']}: {STATUSES[status]}",
                    text="\n".join(lines),
                    tags={"kind": "template_request_status"},
                )
            )
        except Exception:
            # The change is saved and shows on My requests; the email is a courtesy.
            log.exception("status email failed for %s", out["reference"])
    return out


def run(conninfo: str, args: dict[str, Any], mail: Mailer | None) -> Any:
    """One support command from a parsed command line or a migration function event."""
    command = args.get("command")
    tenant = str(args.get("tenant") or "")
    if command == "list":
        return list_requests(conninfo, tenant)
    if command == "show":
        return show_request(conninfo, tenant, str(args.get("ref") or ""))
    if command == "set-status":
        return set_status(
            conninfo,
            tenant,
            str(args.get("ref") or ""),
            str(args.get("status") or ""),
            args.get("reply"),
            mail=mail,
        )
    raise SupportError("Command must be list, show or set-status")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m getaudits_forms.support")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="List a tenant's template requests")
    listing.add_argument("--tenant", required=True)
    show = commands.add_parser("show", help="Show one template request")
    show.add_argument("--tenant", required=True)
    show.add_argument("--ref", required=True)
    change = commands.add_parser("set-status", help="Change a request's status and reply")
    change.add_argument("--tenant", required=True)
    change.add_argument("--ref", required=True)
    change.add_argument("--status", required=True, choices=list(STATUSES))
    change.add_argument("--reply")
    args = parser.parse_args(argv)

    url = os.environ.get("GETAUDITS_SUPPORT_DATABASE_URL")
    if not url:
        print(
            "GETAUDITS_SUPPORT_DATABASE_URL must hold an owner or local superuser url.",
            file=sys.stderr,
        )
        return 2
    from getaudits_shared.mail import transport_from_env

    try:
        result = run(url, vars(args), transport_from_env())
    except SupportError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    rows = result if isinstance(result, list) else [result]
    for r in rows:
        print(
            f"{r['reference']}  {STATUSES[r['status']]:<12} {r['kind']:<8} {r['created_at']}"
            f"  {r['name'] or r['file_name'] or ''}"
        )
        if not isinstance(result, list):
            print(f"\nFrom: {r['requester_name']}\n\n{r['notes']}")
            if r["reply"]:
                print(f"\nReply: {r['reply']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
