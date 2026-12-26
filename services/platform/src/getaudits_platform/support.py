"""Support commands (feature 002 T6; FR-002-12, 13; plan A12). There is no screen for these.

Run as the owner role or a local superuser (never as `platform_app`, which may only read seats):

    GETAUDITS_SUPPORT_DATABASE_URL=postgresql://... python -m getaudits_platform.support \\
        seats --tenant CODE --tier FULL --seats 10        (or --unlimited)
    GETAUDITS_SUPPORT_DATABASE_URL=postgresql://... python -m getaudits_platform.support \\
        transfer-owner --tenant CODE --to person@example.com
    GETAUDITS_SUPPORT_DATABASE_URL=postgresql://... python -m getaudits_platform.support \\
        plan-set --tenant CODE --plan NAME --expires 2027-03-31 [--cycle yearly]
        [--full 25] [--lite 10] [--guest 5]       (009 T18: invoiced customers and corrections)

Each command writes one activity log row with no user and request id "support".
"""

import argparse
import os
import sys
from datetime import UTC, date, datetime, time
from typing import Any

import psycopg
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

TIERS = ("FULL", "LITE", "GUEST")
ACTOR = "support"


class SupportError(Exception):
    pass


def _tenant(conn: psycopg.Connection, code: str) -> str:
    row = conn.execute("SELECT id FROM platform.tenants WHERE code = %s", (code,)).fetchone()
    if row is None:
        raise SupportError(f"No tenant with code {code}")
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(row[0])))
    return row[0]


def _log(
    conn: psycopg.Connection,
    tenant_id: str,
    action: str,
    entity_type: str,
    entity_id: str,
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    conn.execute(
        "INSERT INTO platform.activity_log (id, tenant_id, user_id, action, entity_type,"
        " entity_id, before, after, request_id) VALUES (%s, %s, NULL, %s, %s, %s, %s, %s, %s)",
        (new_id(), tenant_id, action, entity_type, entity_id, Jsonb(before), Jsonb(after), ACTOR),
    )


def reset_second_step(conninfo: str, tenant_code: str, email: str, by: str) -> int:
    """An only Owner lost their phone (031; runbook, A lost phone). Clears GetAudits' record of
    the second step and ends the person's sessions; returns how many. The operator turns the step
    off at the sign-in service themselves, and `by` says who checked the person."""
    if not by.strip():
        raise SupportError("Say who checked the person")
    with psycopg.connect(conninfo) as conn, conn.transaction():
        tenant_id = _tenant(conn, tenant_code)
        row = conn.execute(
            "SELECT id, second_step_at FROM platform.users WHERE tenant_id = %s AND email = %s",
            (tenant_id, email.strip().lower()),
        ).fetchone()
        if row is None:
            raise SupportError("No such person in this organisation")
        conn.execute(
            "UPDATE platform.users SET second_step_at = NULL, updated_at = now()"
            " WHERE tenant_id = %s AND id = %s",
            (tenant_id, row[0]),
        )
        ended = conn.execute(
            "UPDATE platform.user_sessions SET ended_at = now(), end_reason = 'ended'"
            " WHERE tenant_id = %s AND user_id = %s AND ended_at IS NULL",
            (tenant_id, row[0]),
        ).rowcount
        _log(
            conn,
            tenant_id,
            "reset_second_step",
            "user",
            row[0],
            {"second_step": row[1] is not None},
            {"second_step": False, "sessions_ended": ended, "checked_by": by.strip()[:120]},
        )
    return ended


def set_seats(conninfo: str, tenant_code: str, tier: str, seats: int | None) -> None:
    """Change a tier's seat limit; None removes the limit."""
    if tier not in TIERS:
        raise SupportError(f"Tier must be one of {', '.join(TIERS)}")
    if seats is not None and seats < 0:
        raise SupportError("Seats cannot be negative")
    with psycopg.connect(conninfo) as conn, conn.transaction():
        tenant_id = _tenant(conn, tenant_code)
        # Filter by tenant explicitly: a local superuser is not subject to row-level security.
        row = conn.execute(
            "SELECT seats FROM platform.licence_seats WHERE tenant_id = %s AND licence_type = %s"
            " FOR UPDATE",
            (tenant_id, tier),
        ).fetchone()
        old = row[0] if row else None
        # A NULL limit is no limit (009 T18); nothing is deleted (Article 4).
        _upsert_seats(conn, tenant_id, tier, seats)
        _log(
            conn,
            tenant_id,
            "set_seats",
            "licence_seats",
            tenant_id,
            {"licenceType": tier, "seats": old},
            {"licenceType": tier, "seats": seats},
        )


def _upsert_seats(conn: psycopg.Connection, tenant_id: str, tier: str, seats: int | None) -> None:
    conn.execute(
        "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
        " VALUES (%s, %s, %s) ON CONFLICT (tenant_id, licence_type)"
        " DO UPDATE SET seats = EXCLUDED.seats, updated_at = now()",
        (tenant_id, tier, seats),
    )


def set_plan(
    conninfo: str,
    tenant_code: str,
    plan: str,
    expires: date,
    cycle: str | None = None,
    seats: dict[str, int] | None = None,
) -> None:
    """Sets the plan in force by hand (FR-009-33; plan A12): name or catalogue code, cycle, and
    expiry at the end of that day (UTC); seat limits given are set too. Renewals then no longer
    follow a Razorpay subscription, and a failing payment state is cleared."""
    if not plan.strip() or len(plan) > 60:
        raise SupportError("Plan must be 1 to 60 characters")
    if cycle not in (None, "monthly", "yearly"):
        raise SupportError("Cycle must be monthly or yearly")
    for tier, value in (seats or {}).items():
        if tier not in TIERS or value < 0:
            raise SupportError("Seats must be 0 or more for FULL, LITE or GUEST")
    expires_at = datetime.combine(expires, time(23, 59, 59), UTC)
    with psycopg.connect(conninfo) as conn, conn.transaction():
        tenant_id = _tenant(conn, tenant_code)
        row = conn.execute(
            "SELECT plan_code, cycle, expires_at, source FROM platform.tenant_plans"
            " WHERE tenant_id = %s FOR UPDATE",
            (tenant_id,),
        ).fetchone()
        before = (
            {
                "plan": row[0],
                "cycle": row[1],
                "expiresAt": row[2].isoformat() if row[2] else None,
                "source": row[3],
            }
            if row
            else {}
        )
        conn.execute(
            "INSERT INTO platform.tenant_plans (tenant_id, plan_code, cycle, expires_at, source,"
            " subscription_id, payment_state, updated_at) VALUES (%s, %s, %s, %s, 'support', NULL,"
            " 'ok', now()) ON CONFLICT (tenant_id) DO UPDATE SET plan_code = excluded.plan_code,"
            " cycle = excluded.cycle, expires_at = excluded.expires_at, source = 'support',"
            " subscription_id = NULL, payment_state = 'ok', updated_at = now(),"
            " updated_by = NULL",
            (tenant_id, plan.strip(), cycle, expires_at),
        )
        for tier, value in (seats or {}).items():
            _upsert_seats(conn, tenant_id, tier, value)
        _log(
            conn,
            tenant_id,
            "plan_set",
            "tenant_plan",
            tenant_id,
            before,
            {
                "plan": plan.strip(),
                "cycle": cycle,
                "expiresAt": expires_at.isoformat(),
                "source": "support",
                "seats": dict(seats or {}),
            },
        )


def _system_role(conn: psycopg.Connection, tenant_id: str, name: str) -> str:
    row = conn.execute(
        "SELECT id FROM platform.roles WHERE tenant_id = %s AND name = %s AND is_system",
        (tenant_id, name),
    ).fetchone()
    if row is None:
        raise SupportError(f"Tenant has no system role {name}")
    return row[0]


def _set_role(conn: psycopg.Connection, tenant_id: str, user_id: str, role_id: str) -> None:
    conn.execute(
        "DELETE FROM platform.user_roles WHERE tenant_id = %s AND user_id = %s",
        (tenant_id, user_id),
    )
    conn.execute(
        "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
        (tenant_id, user_id, role_id),
    )


def transfer_owner(conninfo: str, tenant_code: str, email: str) -> None:
    """Make the active Full user with `email` the Owner; the former Owner becomes an Admin."""
    with psycopg.connect(conninfo) as conn, conn.transaction():
        tenant_id = _tenant(conn, tenant_code)
        new = conn.execute(
            "SELECT id, status, licence_type, is_owner FROM platform.users"
            " WHERE tenant_id = %s AND lower(email) = lower(%s) FOR UPDATE",
            (tenant_id, email),
        ).fetchone()
        if new is None:
            raise SupportError("No user with this email in the tenant")
        if new[1] != 1 or new[2] != "FULL":
            raise SupportError("The new Owner must be an active user with a Full licence")
        if new[3]:
            raise SupportError("This user is already the Owner")
        old = conn.execute(
            "SELECT id FROM platform.users WHERE tenant_id = %s AND is_owner AND status = 1"
            " FOR UPDATE",
            (tenant_id,),
        ).fetchone()
        owner_role = _system_role(conn, tenant_id, "Owner")
        if old is not None:
            conn.execute(
                "UPDATE platform.users SET is_owner = false, updated_at = now() WHERE id = %s",
                (old[0],),
            )
            _set_role(conn, tenant_id, old[0], _system_role(conn, tenant_id, "Admin"))
        conn.execute(
            "UPDATE platform.users SET is_owner = true, updated_at = now() WHERE id = %s",
            (new[0],),
        )
        _set_role(conn, tenant_id, new[0], owner_role)
        _log(
            conn,
            tenant_id,
            "transfer_owner",
            "user",
            new[0],
            {"ownerUserId": old[0] if old else None},
            {"ownerUserId": new[0]},
        )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m getaudits_platform.support")
    commands = parser.add_subparsers(dest="command", required=True)
    seats = commands.add_parser("seats", help="Change or clear a licence tier's seat limit")
    seats.add_argument("--tenant", required=True)
    seats.add_argument("--tier", required=True, choices=TIERS)
    limit = seats.add_mutually_exclusive_group(required=True)
    limit.add_argument("--seats", type=int)
    limit.add_argument("--unlimited", action="store_true")
    plan = commands.add_parser(
        "plan-set", help="Give a tenant a plan, expiry and seat limits by hand"
    )
    plan.add_argument("--tenant", required=True)
    plan.add_argument("--plan", required=True, help="Catalogue code or plan name")
    plan.add_argument("--expires", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    plan.add_argument("--cycle", choices=("monthly", "yearly"))
    for tier in TIERS:
        plan.add_argument(f"--{tier.lower()}", type=int, help=f"{tier.title()} seat limit")
    owner = commands.add_parser("transfer-owner", help="Move the Owner to another Full user")
    owner.add_argument("--tenant", required=True)
    owner.add_argument("--to", required=True, help="Email of the new Owner")
    args = parser.parse_args(argv)

    url = os.environ.get("GETAUDITS_SUPPORT_DATABASE_URL")
    if not url:
        print("GETAUDITS_SUPPORT_DATABASE_URL must hold an owner or local superuser url.")
        return 2
    try:
        if args.command == "seats":
            set_seats(url, args.tenant, args.tier, None if args.unlimited else args.seats)
        elif args.command == "plan-set":
            seats = {
                tier: getattr(args, tier.lower())
                for tier in TIERS
                if getattr(args, tier.lower()) is not None
            }
            set_plan(url, args.tenant, args.plan, args.expires, args.cycle, seats)
        else:
            transfer_owner(url, args.tenant, args.to)
    except SupportError as exc:
        print(f"Refused: {exc}")
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
