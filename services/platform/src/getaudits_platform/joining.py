"""What the joining service asks of the platform (feature 033 T1; ADR-007).

Two reads say whether someone may be invited: `may_invite` for a company's own people and
`staff_invite` for GetAudits' staff. Three writes make the person who joins: `join_person`,
`join_company` and `join_staff`. Each write

- is all or nothing: the sign-in account comes last, so a failure before it keeps nothing;
- carries the invitation's id, and a repeat answers with the person already made;
- takes up an account left by a failure after it was made (AC-033-13).

Every rule is checked again when the person joins, with the inviter's access at that moment.
The password is passed on to the sign-in service and is never logged, stored or put in an error.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalRefusal, Op
from getaudits_shared.passwords import broken_text
from getaudits_shared.timeutil import utc_now
from psycopg import AsyncCursor

from getaudits_platform.access import require_action
from getaudits_platform.context import ACTIVE, RequestContext
from getaudits_platform.entitlements import load_user, load_user_entitlement
from getaudits_platform.identity import IdentityError, IdentityProvider
from getaudits_platform.repo import users as repo
from getaudits_platform.routes.users import FEATURE, TIERS, check_role, snapshot
from getaudits_platform.sign_up import SignUp, SignUpConfig, SignUpRefusedError, make_company
from getaudits_platform.staff import ROLES as STAFF_ROLES
from getaudits_platform.staff import TEAM, staff_role

MAX_PEOPLE = 200
STAFF_TRIAL_DAYS = 14
MAX_TRIAL_DAYS = 60
LOOKUPS = 8  # sign-in accounts looked up at the same time
_ID = re.compile(r"^[0-9a-f]{32}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_ACCOUNT_REFUSALS = {
    "identity_exists": ("email_in_use", "This email address already has an account."),
    "identity_weak_password": ("weak_password", "The password does not meet the rules."),
}


def _text(args: dict[str, Any], key: str, limit: int = 254) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InternalRefusal("invalid_request", f"{key} is needed.")
    return value.strip()


def _id(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not _ID.match(value):
        raise InternalRefusal("invalid_request", f"{key} must be a 32 character id.")
    return value


def _email(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 254 or not _EMAIL.match(value.strip()):
        raise InternalRefusal("invalid_email", "Enter a full email address.")
    return value.strip().lower()


def _ids(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and _ID.match(v) for v in value):
        raise InternalRefusal("invalid_request", "location_ids must hold 32 character ids.")
    return sorted(set(value))


async def _inviter(cur: AsyncCursor, user_id: str) -> RequestContext:
    """The inviter with today's access, as if they had made the request themselves."""
    await cur.execute(
        "SELECT tenant_id, auth_subject FROM platform.users WHERE id = %s", (user_id,)
    )
    found = await cur.fetchone()
    user = await load_user(cur, found["auth_subject"]) if found else None
    expires = user["licence_expires_at"] if user else None
    if user is None or user["status"] != ACTIVE or (expires and expires <= utc_now()):
        raise InternalRefusal("inviter_gone", "The person who invited you can no longer do so.")
    return RequestContext(
        cur=cur,
        tenant_id=found["tenant_id"],
        user=user,
        access=await load_user_entitlement(cur, user),
        request_id=new_id(),
    )


async def _known_locations(cur: AsyncCursor, ids: list[str]) -> list[str]:
    """The names of the locations, all of which must be active."""
    if not ids:
        return []
    await cur.execute(
        "SELECT name FROM platform.locations WHERE status = 1 AND id::text = ANY(%s) ORDER BY name",
        (ids,),
    )
    names = [row["name"] for row in await cur.fetchall()]
    if len(names) != len(ids):
        raise InternalRefusal("invalid_location", "Choose active locations.")
    return names


async def _company_name(cur: AsyncCursor) -> str:
    await cur.execute("SELECT name FROM platform.tenants")
    return (await cur.fetchone())["name"]


async def _invited_before(cur: AsyncCursor, user_id: str) -> dict[str, Any]:
    """Someone invited the old way who has not signed in yet, as the invitation shows them."""
    person = await repo.get(cur, user_id)
    if person is None:
        raise InternalRefusal("not_found", "Person not found.")
    if person["status"] != repo.INVITED or not person["email"]:
        raise InternalRefusal("already_joined", "This person has already joined.")
    return person


async def _account(call: Callable[..., Any], **params: Any) -> Any:
    try:
        return await asyncio.to_thread(call, **params)
    except IdentityError as exc:
        if exc.code in _ACCOUNT_REFUSALS:
            raise InternalRefusal(*_ACCOUNT_REFUSALS[exc.code]) from exc
        raise InternalRefusal(
            "identity_unavailable", "Sign-in accounts cannot be made now. Try again shortly."
        ) from exc


async def _in_use(cur: AsyncCursor, identity: IdentityProvider, email: str, tenant_id: str) -> bool:
    """Someone in this tenant has the address, or an account of another organisation does."""
    if await repo.email_taken(cur, email):
        return True
    owner = await _account(identity.account_tenant, email=email)
    return owner is not None and owner != tenant_id


async def _joined(cur: AsyncCursor, invitation_id: str) -> dict[str, Any] | None:
    """The person this invitation already made. The lock holds a second request until the first
    has finished, so a double click finds the person instead of making another (AC-033-03)."""
    await cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 33))", (invitation_id,))
    await cur.execute(
        "SELECT u.id AS user_id, u.email, t.code AS company_code FROM platform.users u"
        " JOIN platform.tenants t ON t.id = u.tenant_id WHERE u.invitation_id = %s",
        (invitation_id,),
    )
    return await cur.fetchone()


async def _answer(cur: AsyncCursor, invitation_id: str) -> dict[str, Any]:
    made = await _joined(cur, invitation_id)
    if made is None:
        raise RuntimeError("the person who joined was not saved")
    return dict(made)


async def _log(ctx: RequestContext, person_id: str, action: str) -> None:
    row = await repo.get(ctx.cur, person_id)
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="user",
        entity_id=person_id,
        before=None,
        after=snapshot(row),
        request_id=ctx.request_id,
    )


@dataclass(frozen=True)
class JoiningConfig:
    identity: IdentityProvider | None
    sign_up: SignUpConfig
    staff_tenant: str = ""


def joining_ops(config: Callable[[], JoiningConfig]) -> dict[str, Op]:
    """The operations. `config` is read when one is first needed, so the function starts without
    the sign-in settings where nobody joins (tests, local runs of one service)."""

    def identity() -> IdentityProvider:
        provider = config().identity
        if provider is None:
            raise InternalRefusal("identity_unavailable", "Sign-in accounts cannot be made now.")
        return provider

    async def may_invite(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        """`people`: up to 200 of `{email, role_id, licence_type, location_ids}`, or `{user_id}`
        for someone invited the old way; `waiting`: how many invitations wait for each licence.
        Answers for each person, in order, with no `code` when they may be invited, and with the
        names the invitation shows (FR-033-05, 07, 17)."""
        people, waiting = args.get("people"), args.get("waiting") or {}
        if not isinstance(people, list) or not 0 < len(people) <= MAX_PEOPLE:
            raise InternalRefusal("invalid_request", f"Send 1 to {MAX_PEOPLE} people.")
        ctx = await _inviter(cur, _id(args, "user_id"))
        require_action(ctx.access, FEATURE, "user:portal:create")
        limits, used = await repo.seat_limits(cur), await repo.seats_used(cur)
        used = {t: used.get(t, 0) + int(waiting.get(t, 0)) for t in TIERS}
        room = asyncio.Semaphore(LOOKUPS)
        provider = identity()

        async def owner_of(email: str) -> str | None:
            async with room:
                return await _account(provider.account_tenant, email=email)

        addresses = [
            e.strip().lower()
            for p in people
            if isinstance(e := p.get("email"), str) and _EMAIL.match(e.strip())
        ]
        distinct = sorted(set(addresses))
        owners = dict(
            zip(distinct, await asyncio.gather(*(owner_of(e) for e in distinct)), strict=True)
        )
        roles: dict[tuple[str, str], tuple[str, str] | str] = {}

        async def role_name(role_id: str, tier: Any) -> str:
            """The role's name, once this person may give it with this licence."""
            if (role_id, tier) not in roles:
                try:
                    roles[role_id, tier] = (await check_role(ctx, role_id, tier))["name"]
                except ApiError as exc:
                    roles[role_id, tier] = (exc.code, exc.message)
            found = roles[role_id, tier]
            if isinstance(found, tuple):
                raise InternalRefusal(*found)
            return found

        seen: set[str] = set()
        answers = []
        for person in people:
            try:
                if person.get("user_id"):
                    answers.append(await _resend_to(ctx, _id(person, "user_id"), role_name))
                    continue
                email = _email(person.get("email"))
                if email in seen:
                    raise InternalRefusal("repeated", "This address is in the list twice.")
                seen.add(email)
                role_id, tier = _id(person, "role_id"), person.get("licence_type")
                named = await role_name(role_id, tier)
                places = await _known_locations(cur, _ids(person.get("location_ids")))
                if await repo.email_taken(cur, email) or owners[email] not in (
                    None,
                    ctx.tenant_id,
                ):
                    raise InternalRefusal("email_in_use", "This address already has an account.")
                if tier in limits and used[tier] + 1 > limits[tier]:
                    raise InternalRefusal("no_seats", f"No {tier.title()} licence is free.")
                used[tier] += 1
                answers.append(
                    {
                        "email": email,
                        "code": None,
                        "message": None,
                        "role_name": named,
                        "location_names": places,
                    }
                )
            except InternalRefusal as no:
                email = str(person.get("email") or "").strip().lower()[:254]
                answers.append({"email": email, "code": no.code, "message": no.message})
        return {
            "people": answers,
            "company": await _company_name(cur),
            "inviter": {"name": ctx.user["name"], "email": ctx.user["email"]},
        }

    async def _resend_to(
        ctx: RequestContext, user_id: str, role_name: Callable[..., Awaitable[str]]
    ) -> dict[str, Any]:
        person = await _invited_before(ctx.cur, user_id)
        tier = person["licence_type"]
        # The link signs someone in as this person, so it is only for those who may give the role.
        named = await role_name(person["role_id"], tier) if person["role_id"] else ""
        places = person["responsible_location_ids"] or []
        await ctx.cur.execute(
            "SELECT name FROM platform.locations WHERE id::text = ANY(%s) ORDER BY name", (places,)
        )
        return {
            "email": person["email"].lower(),
            "code": None,
            "message": None,
            "first_name": person["first_name"],
            "last_name": person["last_name"],
            "licence_type": tier,
            "role_id": person["role_id"],
            "role_name": named,
            "location_ids": places,
            "location_names": [row["name"] for row in await ctx.cur.fetchall()],
        }

    async def join_person(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        invitation_id, email = _id(args, "invitation_id"), _email(args.get("email"))
        if done := await _joined(cur, invitation_id):
            return dict(done)
        ctx = await _inviter(cur, _id(args, "invited_by"))
        require_action(ctx.access, FEATURE, "user:portal:create")
        if args.get("user_id"):
            return await _first_password(ctx, _id(args, "user_id"), invitation_id, args)
        role_id, tier = _id(args, "role_id"), args.get("licence_type")
        first, last = _text(args, "first_name", 60), _text(args, "last_name", 60)
        locations = _ids(args.get("location_ids"))
        await check_role(ctx, role_id, tier)
        await _known_locations(cur, locations)
        # One at a time for a licence, so two people cannot both take the last one.
        await cur.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 34))", (ctx.tenant_id,)
        )
        limits = await repo.seat_limits(cur)
        if tier in limits and (await repo.seats_used(cur)).get(tier, 0) + 1 > limits[tier]:
            raise InternalRefusal("no_seats", "There is no free licence.")
        if await _in_use(cur, identity(), email, ctx.tenant_id):
            raise InternalRefusal(*_ACCOUNT_REFUSALS["identity_exists"])
        person_id = await _add(ctx, invitation_id, email, first, last, tier)
        await repo.set_role(cur, ctx.tenant_id, person_id, role_id)
        if locations:
            await repo.update(cur, person_id, {"responsible_location_ids": locations})
        await _log(ctx, person_id, "join")
        await _make_account(ctx, person_id, email, first, last, args)
        return await _answer(cur, invitation_id)

    async def _first_password(
        ctx: RequestContext, user_id: str, invitation_id: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        """Someone invited the old way chooses a password; the rest stays as it is (FR-033-17)."""
        person = await repo.get(ctx.cur, user_id, for_update=True)
        if person is None or person["status"] != repo.INVITED:
            raise InternalRefusal("already_joined", "This person has already joined.")
        await repo.update(ctx.cur, user_id, {"invitation_id": invitation_id})
        await _log(ctx, user_id, "join")
        await _account(identity().set_password, email=person["email"], password=_password(args))
        return await _answer(ctx.cur, invitation_id)

    async def _add(
        ctx: RequestContext, invitation_id: str, email: str, first: str, last: str, tier: str
    ) -> str:
        person_id = new_id()
        await repo.insert(
            ctx.cur,
            {
                "id": person_id,
                "tenant_id": ctx.tenant_id,
                "auth_subject": f"pending-{person_id}",
                "name": f"{first} {last}",
                "first_name": first,
                "last_name": last,
                "email": email,
                "mobile_country_code": None,
                "phone": None,
                "licence_type": tier,
                "tags": [],
                "reports_to_user_id": None,
                "licence_expires_at": None,
            },
        )
        await repo.update(ctx.cur, person_id, {"invitation_id": invitation_id})
        return person_id

    async def _make_account(
        ctx: RequestContext, person_id: str, email: str, first: str, last: str, args: dict[str, Any]
    ) -> None:
        """Last: it cannot be rolled back, so nothing that can refuse may follow it."""
        subject = await _account(
            identity().create,
            email=email,
            first_name=first,
            last_name=last,
            tenant_id=ctx.tenant_id,
            password=_password(args),
        )
        await repo.update(ctx.cur, person_id, {"auth_subject": subject})

    async def _staff(cur: AsyncCursor, user_id: str) -> tuple[RequestContext, str]:
        ctx = await _inviter(cur, user_id)
        await cur.execute("SELECT code FROM platform.tenants")
        code = (await cur.fetchone())["code"]
        role = await staff_role(cur, code, ctx.user, config().staff_tenant)
        if role is None:
            raise InternalRefusal("not_found", "Not found.")
        if ctx.user["second_step_at"] is None:
            raise InternalRefusal("second_step_needed", "You need a second step first.")
        return ctx, role

    async def staff_invite(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        """May this member of staff see invitations (`kind` empty), invite a company with
        `trial_days`, or invite a colleague as `role`? `note` adds a line to the staff log.
        (FR-033-10, 11, 14, 18)"""
        ctx, role = await _staff(cur, _id(args, "user_id"))
        kind = args.get("kind")
        owner = TEAM in STAFF_ROLES[role]
        if kind == "company":
            days = args.get("trial_days")
            most = MAX_TRIAL_DAYS if owner else STAFF_TRIAL_DAYS
            allowed = isinstance(days, int) and (1 <= days <= most if owner else days == most)
            if not allowed:
                raise InternalRefusal(
                    "trial_length",
                    f"Choose 1 to {MAX_TRIAL_DAYS} days."
                    if owner
                    else f"Staff can offer a {STAFF_TRIAL_DAYS} day trial.",
                )
        elif kind == "staff":
            if not owner:
                raise InternalRefusal("forbidden", "Only the product owner can invite colleagues.")
            if args.get("role") not in STAFF_ROLES:
                raise InternalRefusal("invalid_role", "Choose a staff role.")
        elif kind is not None:
            raise InternalRefusal("invalid_request", "kind must be company or staff.")
        in_use = False
        if args.get("email"):
            in_use = await _in_use(cur, identity(), _email(args["email"]), ctx.tenant_id)
        if in_use:
            raise InternalRefusal(*_ACCOUNT_REFUSALS["identity_exists"])
        await cur.execute(
            "SELECT count(*) AS n FROM platform.staff_members m"
            " JOIN platform.users u ON u.tenant_id = m.tenant_id AND u.id = m.user_id"
            " WHERE m.role = 'product_owner' AND m.status = 1 AND u.status <> 2"
        )
        owners = (await cur.fetchone())["n"]
        if args.get("note"):
            await _staff_log(ctx, _text(args, "note", 300))
        return {
            "name": ctx.user["name"],
            "email": ctx.user["email"],
            "role": role,
            "product_owners": owners,
        }

    async def _staff_log(ctx: RequestContext, detail: str) -> None:
        await ctx.cur.execute(
            "INSERT INTO platform.staff_log (id, tenant_id, user_id, action, detail)"
            " VALUES (%s, %s, %s, 'invitation', %s)",
            (new_id(), ctx.tenant_id, ctx.user["id"], detail),
        )

    async def join_staff(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        """A colleague: a person of GetAudits' own organisation with a staff role and no other
        access there. The staff pages stay closed until they add a second step."""
        invitation_id, email = _id(args, "invitation_id"), _email(args.get("email"))
        if done := await _joined(cur, invitation_id):
            return dict(done)
        inviter = _id(args, "invited_by")
        await staff_invite(cur, {"user_id": inviter, "kind": "staff", "role": args.get("role")})
        ctx, _ = await _staff(cur, inviter)
        first, last = _text(args, "first_name", 60), _text(args, "last_name", 60)
        if await _in_use(cur, identity(), email, ctx.tenant_id):
            raise InternalRefusal(*_ACCOUNT_REFUSALS["identity_exists"])
        person_id = await _add(ctx, invitation_id, email, first, last, "GUEST")
        await cur.execute(
            "INSERT INTO platform.staff_members (tenant_id, user_id, role) VALUES (%s, %s, %s)",
            (ctx.tenant_id, person_id, args["role"]),
        )
        await cur.execute(
            "INSERT INTO platform.staff_log (id, tenant_id, user_id, action, detail)"
            " VALUES (%s, %s, %s, 'team', %s)",
            (new_id(), ctx.tenant_id, inviter, f"{first} {last} joined as {args['role']}"),
        )
        await _log(ctx, person_id, "join")
        await _make_account(ctx, person_id, email, first, last, args)
        return await _answer(cur, invitation_id)

    async def join_company(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
        """The company and its Owner. The request runs in the new tenant, whose id was chosen
        when the invitation was made, so a repeat finds the company it made."""
        invitation_id, email = _id(args, "invitation_id"), _email(args.get("email"))
        if done := await _joined(cur, invitation_id):
            return dict(done)
        name = _text(args, "company_name", 120)
        first, last = _text(args, "first_name", 60), _text(args, "last_name", 60)
        days = args.get("trial_days")
        if not isinstance(days, int) or not 1 <= days <= MAX_TRIAL_DAYS:
            raise InternalRefusal("trial_length", f"Choose 1 to {MAX_TRIAL_DAYS} days.")
        password, tenant_id = _password(args), _id(args, "new_tenant_id")
        asked = SignUp(name, first, last, email, address="invitation")
        try:
            owner_id, _ = await make_company(
                cur, tenant_id, config().sign_up, asked, days, invitation_id
            )
        except SignUpRefusedError as exc:
            if exc.code == "email_in_use":
                raise InternalRefusal(*_ACCOUNT_REFUSALS["identity_exists"]) from exc
            raise InternalRefusal("busy", "This is busy. Try again shortly.") from exc
        subject = await _account(
            identity().create,
            email=email,
            first_name=first,
            last_name=last,
            tenant_id=tenant_id,
            password=password,
        )
        await repo.update(cur, owner_id, {"auth_subject": subject})
        return await _answer(cur, invitation_id)

    def answers_refusals(op: Op) -> Op:
        async def run(cur: AsyncCursor, args: dict[str, Any]) -> Any:
            try:
                return await op(cur, args)
            except ApiError as exc:
                raise InternalRefusal(exc.code, exc.message) from exc

        return run

    ops: dict[str, Callable[..., Awaitable[Any]]] = {
        "may_invite": may_invite,
        "join_person": join_person,
        "staff_invite": staff_invite,
        "join_staff": join_staff,
        "join_company": join_company,
    }
    return {name: answers_refusals(op) for name, op in ops.items()}


def _password(args: dict[str, Any]) -> str:
    value = args.get("password")
    if not isinstance(value, str) or not value:
        raise InternalRefusal("weak_password", "Choose a password.")
    if broken := broken_text(value):
        raise InternalRefusal("weak_password", broken)
    return value
