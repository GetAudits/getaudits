"""Sign up for a free trial (feature 021 T1; FR-021-02 to 04, 07; plan Parts, A1, A3).

A sign-up makes what operator provisioning makes (013, `provision.py`): the tenant with its
defaults, its first company, and the person as its Owner with a Full licence and the Owner role.
It also starts the trial plan and sets the trial's licence limits. It runs as `platform_app`,
so the two parts it may not do are database functions (migration 0020): `sign_up_check` reads the
limits and finds a free company code across tenants, and `start_trial` creates the tenant the
transaction's `app.tenant_id` names. Everything else is written under row-level security.

The Cognito invite comes last before the commit, as in provisioning: a failed invite keeps
nothing, and an email that already has an account is refused without a trace.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
from dataclasses import dataclass

from getaudits_shared.db import tenant_transaction
from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from getaudits_platform.billing import set_seats
from getaudits_platform.identity import IdentityError, IdentityProvider

TRIAL_SEATS = {"FULL": 5, "LITE": 5, "GUEST": 5}  # plan A1
CODE_BASE_LENGTH = 12
NO_LIMIT = 2**31 - 1
SIGN_UP_LOCK = 21021  # one sign-up at a time, so the limits count every committed one


@dataclass(frozen=True)
class SignUpConfig:
    enabled: bool = True
    per_hour: int = 3
    per_day: int = 50
    trial_days: int = 14
    hash_key: str = ""


@dataclass(frozen=True)
class SignUp:
    company_name: str
    first_name: str
    last_name: str
    email: str
    address: str


class SignUpRefusedError(Exception):
    """`code` is `email_in_use` or `sign_up_busy`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def code_base(company_name: str) -> str:
    """The company code's base: the name's letters and digits, upper case, at most 12; a name
    with none (all symbols, or another script) falls back to `TRIAL`."""
    base = re.sub(r"[^A-Z0-9]", "", company_name.upper())[:CODE_BASE_LENGTH]
    return base if len(base) >= 2 else "TRIAL"


def _hash(key: str, value: str) -> str:
    """Keyed, so a copy of the table cannot be matched against a list of emails or addresses."""
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()


def address_hash(key: str, address: str) -> str:
    return _hash(key, address)


async def sign_up(
    pool: AsyncConnectionPool,
    identity: IdentityProvider,
    config: SignUpConfig,
    request: SignUp,
) -> dict[str, str]:
    """Create the trial tenant and its Owner; return the company code. Raises SignUpRefusedError."""
    tenant_id = new_id()
    async with tenant_transaction(pool, tenant_id) as cur:
        user_id, code = await make_company(cur, tenant_id, config, request, config.trial_days)
        # The invite comes after every other write: it cannot be rolled back, so nothing that can
        # fail on the data may follow it, and a failed invite rolls everything back.
        try:
            subject = await asyncio.to_thread(
                identity.invite,
                email=request.email.strip().lower(),
                first_name=request.first_name,
                last_name=request.last_name,
                tenant_id=tenant_id,
            )
        except IdentityError as exc:
            if exc.code == "identity_exists":
                raise SignUpRefusedError("email_in_use") from exc
            raise
        await cur.execute(
            "UPDATE platform.users SET auth_subject = %s WHERE id = %s", (subject, user_id)
        )
    return {"company_code": code}


async def make_company(
    cur: AsyncCursor,
    tenant_id: str,
    config: SignUpConfig,
    request: SignUp,
    trial_days: int,
    invitation_id: str | None = None,
) -> tuple[str, str]:
    """Everything but the sign-in account, in the caller's transaction for the new tenant: the
    Owner's id and the company code. Someone GetAudits invited (033) is not held back by the
    limits on the public form, which are there for people nobody knows."""
    email = request.email.strip().lower()
    email_hash = _hash(config.hash_key, email)
    from_address = address_hash(config.hash_key, request.address)
    await cur.execute("SELECT pg_advisory_xact_lock(%s)", (SIGN_UP_LOCK,))
    await cur.execute(
        "SELECT refusal, code FROM platform.sign_up_check(%s, %s, %s, %s, %s)",
        (
            email_hash,
            from_address,
            NO_LIMIT if invitation_id else config.per_hour,
            NO_LIMIT if invitation_id else config.per_day,
            code_base(request.company_name),
        ),
    )
    check = await cur.fetchone()
    refusal, code = check["refusal"], check["code"]
    if refusal:
        raise SignUpRefusedError(refusal)
    if code is None:
        raise SignUpRefusedError("sign_up_busy")
    await cur.execute(
        "SELECT platform.start_trial(%s, %s, %s)", (request.company_name, code, trial_days)
    )
    await cur.execute(
        "INSERT INTO platform.sign_up_attempts (tenant_id, email_hash, address_hash)"
        " VALUES (%s, %s, %s)",
        (tenant_id, email_hash, from_address),
    )
    await cur.execute("SELECT id FROM platform.roles WHERE name = 'Owner'")
    owner_role = await cur.fetchone()
    await cur.execute("SELECT id FROM platform.hierarchy_nodes WHERE code = 'GLOBAL'")
    root = await cur.fetchone()
    if owner_role is None or root is None:
        raise RuntimeError("the tenant defaults have no Owner role or root node")
    user_id = new_id()
    # The Owner's row holds its own id until the sign-in service answers with the real one.
    await cur.execute(
        "INSERT INTO platform.users (id, tenant_id, auth_subject, name, email,"
        " licence_type, hierarchy_node_id, is_owner, invitation_id)"
        " VALUES (%s, %s, %s, %s, %s, 'FULL', %s, true, %s)",
        (
            user_id,
            tenant_id,
            user_id,
            f"{request.first_name} {request.last_name}",
            email,
            root["id"],
            invitation_id,
        ),
    )
    await cur.execute(
        "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
        (tenant_id, user_id, owner_role["id"]),
    )
    await _first_company(cur, tenant_id, request.company_name, code, user_id)
    for tier, seats in TRIAL_SEATS.items():
        await set_seats(cur, tenant_id, tier, seats)
    return user_id, code


async def _first_company(cur, tenant_id: str, name: str, code: str, owner_id: str) -> None:
    """As provisioning's first company (`provision._first_company`), with its activity log row
    (constitution Article 5) in the Owner's name."""
    company_id = new_id()
    await cur.execute(
        "INSERT INTO platform.code_counters (tenant_id, kind, next_value)"
        " VALUES (%s, 'company', 2)",
        (tenant_id,),
    )
    company_code = f"{code}-CO-00001"
    await cur.execute(
        "INSERT INTO platform.companies (id, tenant_id, name, code) VALUES (%s, %s, %s, %s)",
        (company_id, tenant_id, name, company_code),
    )
    await cur.execute(
        "INSERT INTO platform.activity_log"
        " (id, tenant_id, user_id, at, action, entity_type, entity_id, before, after, request_id)"
        " VALUES (%s, %s, %s, %s, 'create', 'company', %s, NULL, %s, NULL)",
        (
            new_id(),
            tenant_id,
            owner_id,
            utc_now(),
            company_id,
            Jsonb({"id": company_id, "name": name, "code": company_code, "status": 1}),
        ),
    )
