# ruff: noqa: S608  (constant pieces of SQL are joined here; every value is a parameter)
"""The staff console: customers, the support inbox, announcements, staff and their log (feature
027; FR-027-05 to 13). Every route starts with `staff_context`, which answers 404 to anyone who is
not GetAudits' own staff.

Staff see an organisation's plan, people counts and requests. No route here returns an audit, a
photo, a report or an answer.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor

from getaudits_platform import staff as s
from getaudits_platform.billing import LIVE, TRIAL, read_plan, read_seats, set_seats
from getaudits_platform.context import ARCHIVED, INVITED, request_id_of
from getaudits_platform.entitlements import load_roles
from getaudits_platform.repo import users as users_repo
from getaudits_platform.routes.help import SELECT as HELP_SELECT
from getaudits_platform.routes.help import read_messages, request_out, send_later
from getaudits_platform.routes.users import _identity
from getaudits_platform.schemas import help as h

router = APIRouter(prefix="/staff", tags=["staff"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
PageNo = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str, Query(max_length=100)]
STATES = {1: "active", 2: "archived", 3: "invited"}
MONTHS = 6

# A customer's health, from its plan and when anyone last used GetAudits. Nobody having used it
# counts from the day the customer joined, so a new one is not called at risk.
HEALTH = """CASE
  WHEN source = 'trial' AND expires_at <= now() THEN 'trial_ended'
  WHEN source = 'trial' AND coalesce(last_active_at, created_at) < now() - interval '5 days'
    THEN 'trial_quiet'
  WHEN source = 'trial' THEN 'trial'
  WHEN payment_state <> 'ok' OR expires_at <= now() THEN 'payment'
  WHEN coalesce(last_active_at, created_at) < now() - interval '14 days' THEN 'at_risk'
  ELSE 'healthy' END"""
# GetAudits' own organisation is not a customer.
CUSTOMERS = (
    f"(SELECT c.*, {HEALTH} AS health FROM platform.staff_customers(%(me)s) c"
    " WHERE c.id <> %(home)s) q"
)
REQUESTS = "platform.staff_requests(%(me)s) r"


def _params(staff: s.StaffContext, **more: Any) -> dict[str, Any]:
    return {"me": staff.user_id, "home": staff.ctx.tenant_id, **more}


def _like(text: str) -> str:
    return "%" + text.strip().replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_") + "%"


def _plan_name(request: Request, code: str | None) -> str | None:
    if code is None:
        return None
    setup = request.app.state.billing
    plan = setup.catalogue.plan(code) if setup else None
    return plan.name if plan else ("Free trial" if code == TRIAL else code)


def _customer(request: Request, row: dict[str, Any]) -> h.StaffCustomerRow:
    return h.StaffCustomerRow(
        id=row["id"],
        name=row["name"],
        code=row["code"],
        plan=_plan_name(request, row["plan_code"]),
        trial=row["source"] == TRIAL,
        expires_at=row["expires_at"],
        people=row["people"],
        licences=row["licences"],
        last_active_at=row["last_active_at"],
        open_requests=row["open_requests"],
        health=row["health"],
        created_at=row["created_at"],
    )


def _request_row(row: dict[str, Any]) -> h.StaffRequestRow:
    return h.StaffRequestRow(
        customer_id=row["tenant_id"],
        customer_name=row["tenant_name"],
        **{
            k: row[k]
            for k in h.StaffRequestRow.model_fields
            if k not in ("customer_id", "customer_name")
        },
    )


async def _one(cur: AsyncCursor, sql: str, params: dict[str, Any]) -> dict[str, Any]:
    await cur.execute(sql, params)
    row = await cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Not found")
    return row


async def _customer_log(
    request: Request,
    cur: AsyncCursor,
    customer_id: str,
    action: str,
    entity: str,
    entity_id: str,
    after: dict[str, Any],
    before: dict[str, Any] | None = None,
) -> None:
    """The customer's own activity log says what GetAudits did, and nobody is named."""
    await write_activity(
        cur,
        tenant_id=customer_id,
        user_id=None,
        user_name="GetAudits support",
        action=action,
        entity_type=entity,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=request_id_of(request),
    )


@router.get("/overview", response_model=h.StaffOverview, summary="What needs a decision today")
async def overview(request: Request, claims: ClaimsDep) -> h.StaffOverview:
    async with s.staff_context(request, claims, s.VIEW) as staff:
        params = _params(staff, months=MONTHS)
        totals = await _one(
            staff.cur,
            "SELECT count(*) AS organisations,"
            " count(*) FILTER (WHERE source <> 'trial' AND plan_code IS NOT NULL) AS paying,"
            " count(*) FILTER (WHERE source = 'trial' AND expires_at > now()) AS trials,"
            " count(*) FILTER (WHERE last_active_at > now() - interval '7 days')"
            f" AS active_this_week FROM {CUSTOMERS}",
            params,
        )
        await staff.cur.execute(
            f"SELECT * FROM {CUSTOMERS} WHERE health IN ('payment', 'at_risk')"
            " OR (source = 'trial' AND expires_at BETWEEN now() AND now() + interval '7 days')"
            " ORDER BY (health = 'payment') DESC, (source = 'trial') DESC, expires_at NULLS LAST,"
            " name LIMIT 8",
            params,
        )
        look_at = [_customer(request, r) for r in await staff.cur.fetchall()]
        await staff.cur.execute(
            "SELECT to_char(m.month, 'YYYY-MM') AS month, count(q.id) AS count"
            " FROM generate_series(date_trunc('month', now()) - make_interval(months =>"
            " %(months)s - 1), date_trunc('month', now()), interval '1 month') AS m(month)"
            f" LEFT JOIN {CUSTOMERS} ON date_trunc('month', q.created_at) = m.month"
            " GROUP BY m.month ORDER BY m.month",
            params,
        )
        joined = [h.MonthCount(**r) for r in await staff.cur.fetchall()]
        helped = await _one(
            staff.cur,
            "SELECT count(*) FILTER (WHERE status <> 'closed') AS open,"
            " count(*) FILTER (WHERE status <> 'closed' AND answered_at IS NULL) AS unanswered,"
            " count(*) FILTER (WHERE closed_at > now() - interval '7 days') AS closed_this_week,"
            " (percentile_cont(0.5) WITHIN GROUP (ORDER BY"
            " extract(epoch FROM answered_at - created_at) / 60)"
            " FILTER (WHERE created_at > now() - interval '30 days'))::int AS first_answer_minutes"
            f" FROM {REQUESTS}",
            params,
        )
    return h.StaffOverview(
        totals=h.StaffTotals(**totals),
        help=h.StaffHelpTotals(**helped),
        look_at=look_at,
        joined=joined,
    )


Group = Literal["all", "paying", "trial", "attention"]
GROUPS: dict[str, str] = {
    "all": "true",
    "paying": "source <> 'trial' AND plan_code IS NOT NULL",
    "trial": "source = 'trial'",
    "attention": "health IN ('payment', 'at_risk', 'trial_quiet')",
}


@router.get("/customers", response_model=h.StaffCustomerPage, summary="Every organisation")
async def customers(
    request: Request,
    claims: ClaimsDep,
    group: Group = "all",
    search: Search = "",
    page: PageNo = 1,
    size: Size = 25,
) -> h.StaffCustomerPage:
    async with s.staff_context(request, claims, s.VIEW) as staff:
        where = f" WHERE {GROUPS[group]} AND (name ILIKE %(like)s OR code ILIKE %(like)s)"
        params = _params(staff, like=_like(search), size=size, skip=(page - 1) * size)
        total = await _one(staff.cur, f"SELECT count(*) AS n FROM {CUSTOMERS}{where}", params)
        await staff.cur.execute(
            f"SELECT * FROM {CUSTOMERS}{where}"
            " ORDER BY lower(name), id LIMIT %(size)s OFFSET %(skip)s",
            params,
        )
        rows = await staff.cur.fetchall()
    return h.StaffCustomerPage(items=[_customer(request, r) for r in rows], total=total["n"])


async def _notes(staff: s.StaffContext, column: str, value: str) -> list[h.StaffNoteOut]:
    await staff.cur.execute(
        "SELECT n.id, u.name AS author, n.body, n.at FROM platform.staff_notes n"
        " JOIN platform.users u ON u.tenant_id = n.tenant_id AND u.id = n.user_id"
        f" WHERE n.{column} = %s ORDER BY n.at DESC LIMIT 100",
        (value,),
    )
    return [h.StaffNoteOut(**r) for r in await staff.cur.fetchall()]


LOG_SELECT = (
    "SELECT l.id, l.at, u.name AS person, l.action, l.customer_id, l.customer_name, l.detail"
    " FROM platform.staff_log l"
    " JOIN platform.users u ON u.tenant_id = l.tenant_id AND u.id = l.user_id"
)


async def _customer_detail(
    request: Request, staff: s.StaffContext, customer_id: str
) -> h.StaffCustomer:
    row = await _one(
        staff.cur,
        f"SELECT * FROM {CUSTOMERS} WHERE id = %(id)s",
        _params(staff, id=customer_id),
    )
    async with s.customer_transaction(request, staff, customer_id) as (cur, _):
        limits, used = await read_seats(cur), await users_repo.seats_used(cur)
        counts = await _one(
            cur,
            "SELECT (SELECT count(*) FROM platform.companies WHERE status = 1) AS companies,"
            " (SELECT count(*) FROM platform.locations WHERE status = 1) AS locations",
            {},
        )
        await cur.execute(
            "SELECT name, email FROM platform.users WHERE is_owner AND status <> 2"
            " ORDER BY created_at LIMIT 1"
        )
        owner = await cur.fetchone() or {"name": None, "email": None}
        await cur.execute(
            HELP_SELECT + " ORDER BY (h.status = 'closed'), h.updated_at DESC LIMIT 10"
        )
        asked = [request_out(r) for r in await cur.fetchall()]
    await staff.cur.execute(
        LOG_SELECT + " WHERE l.customer_id = %s ORDER BY l.at DESC LIMIT 20", (customer_id,)
    )
    entries = [h.StaffLogRow(**r) for r in await staff.cur.fetchall()]
    setup = request.app.state.billing
    return h.StaffCustomer(
        plans=[
            h.StaffPlanChoice(code=p.code, name=p.name)
            for p in (setup.catalogue.plans if setup else ())
        ],
        **_customer(request, row).model_dump(),
        cycle=row["cycle"],
        payment_state=row["payment_state"] or "ok",
        paid_by_card=row["source"] == "provider",
        seats=[
            h.StaffSeat(licence_type=tier, used=used.get(tier, 0), limit=limits[tier])
            for tier in ("FULL", "LITE", "GUEST")
        ],
        companies=counts["companies"],
        locations=counts["locations"],
        owner_name=owner["name"],
        owner_email=owner["email"],
        requests=asked,
        notes=await _notes(staff, "customer_id", customer_id),
        log=entries,
    )


@router.get("/customers/{customer_id}", response_model=h.StaffCustomer, summary="One organisation")
async def customer(customer_id: str, request: Request, claims: ClaimsDep) -> h.StaffCustomer:
    async with s.staff_context(request, claims, s.VIEW) as staff:
        return await _customer_detail(request, staff, customer_id)


@router.post(
    "/customers/{customer_id}/notes", response_model=h.StaffCustomer, summary="Add a staff note"
)
async def add_note(
    customer_id: str, body: h.StaffNoteIn, request: Request, claims: ClaimsDep
) -> h.StaffCustomer:
    async with s.staff_context(request, claims, s.HELP) as staff:
        async with s.customer_transaction(request, staff, customer_id) as (cur, tenant):
            if body.request_id is not None:
                await _one(
                    cur,
                    "SELECT id FROM platform.help_requests WHERE id = %(id)s",
                    {"id": body.request_id},
                )
        await staff.cur.execute(
            "INSERT INTO platform.staff_notes (id, tenant_id, user_id, customer_id, request_id,"
            " body) VALUES (%s, %s, %s, %s, %s, %s)",
            (
                new_id(),
                staff.ctx.tenant_id,
                staff.user_id,
                customer_id,
                body.request_id,
                body.body,
            ),
        )
        await s.log_staff(staff, "note", tenant)
        return await _customer_detail(request, staff, customer_id)


async def _locked_plan(cur: AsyncCursor) -> dict[str, Any] | None:
    await cur.execute("SELECT tenant_id FROM platform.tenant_plans FOR UPDATE")
    await cur.fetchone()
    return await read_plan(cur)


@router.put(
    "/customers/{customer_id}/plan", response_model=h.StaffCustomer, summary="A plan given by hand"
)
async def set_plan(
    customer_id: str, body: h.StaffPlanIn, request: Request, claims: ClaimsDep
) -> h.StaffCustomer:
    """For customers who pay by invoice. The plan's own Lite and Guest seats apply."""
    try:
        expires = datetime.combine(date.fromisoformat(body.expires_on), time(23, 59, 59), UTC)
    except ValueError as exc:
        raise ApiError(422, "invalid_date", "Choose a real date", {"field": "expiresOn"}) from exc
    if expires <= datetime.now(UTC):
        raise ApiError(422, "invalid_date", "Choose a date after today", {"field": "expiresOn"})
    setup = request.app.state.billing
    plan = setup.catalogue.plan(body.plan) if setup else None
    if plan is None:
        raise ApiError(422, "unknown_plan", "Choose one of the plans", {"field": "plan"})
    async with s.staff_context(request, claims, s.PLANS) as staff:
        async with s.customer_transaction(request, staff, customer_id) as (cur, tenant):
            before = await _locked_plan(cur)
            await cur.execute(
                "SELECT 1 FROM platform.subscriptions WHERE status = ANY(%s) LIMIT 1", (list(LIVE),)
            )
            if await cur.fetchone() is not None:
                raise ApiError(
                    409,
                    "paid_by_card",
                    "This customer pays by card, so their plan follows the payments.",
                )
            used = await users_repo.seats_used(cur)
            seats = {
                "FULL": body.full_licences,
                "LITE": plan.lite_seats,
                "GUEST": plan.guest_seats,
            }
            for tier, limit in seats.items():
                if limit is not None and used.get(tier, 0) > limit:
                    raise ApiError(
                        409,
                        "below_used",
                        f"{used[tier]} {tier.title()} licences are in use, more than the {limit}"
                        " this plan would give.",
                    )
            await cur.execute(
                "INSERT INTO platform.tenant_plans (tenant_id, plan_code, cycle, expires_at,"
                " source, payment_state, updated_at) VALUES (%s, %s, %s, %s, 'support', 'ok',"
                " now()) ON CONFLICT (tenant_id) DO UPDATE SET plan_code = excluded.plan_code,"
                " cycle = excluded.cycle, expires_at = excluded.expires_at, source = 'support',"
                " subscription_id = NULL, payment_state = 'ok', updated_at = now(),"
                " updated_by = NULL",
                (customer_id, plan.code, body.cycle, expires),
            )
            for tier, limit in seats.items():
                await set_seats(cur, customer_id, tier, limit)
            await _customer_log(
                request,
                cur,
                customer_id,
                "plan_set",
                "tenant_plan",
                customer_id,
                {"plan": plan.code, "cycle": body.cycle, "expiresAt": expires.isoformat()}
                | {"fullLicences": body.full_licences},
                {
                    "plan": before["plan_code"],
                    "cycle": before["cycle"],
                    "expiresAt": before["expires_at"].isoformat() if before["expires_at"] else None,
                }
                if before
                else None,
            )
        await s.log_staff(
            staff,
            "plan",
            tenant,
            f"{plan.name}, {body.full_licences} Full licences, to {body.expires_on}. {body.reason}",
        )
        return await _customer_detail(request, staff, customer_id)


@router.post(
    "/customers/{customer_id}/trial-days", response_model=h.StaffCustomer, summary="Longer trial"
)
async def longer_trial(
    customer_id: str, body: h.StaffTrialIn, request: Request, claims: ClaimsDep
) -> h.StaffCustomer:
    async with s.staff_context(request, claims, s.PLANS) as staff:
        async with s.customer_transaction(request, staff, customer_id) as (cur, tenant):
            before = await _locked_plan(cur)
            if before is None or before["source"] != TRIAL or before["expires_at"] is None:
                raise ApiError(409, "not_on_trial", "This organisation is not on a trial")
            start = max(before["expires_at"], datetime.now(UTC))
            expires = start + timedelta(days=body.days)
            await cur.execute(
                "UPDATE platform.tenant_plans SET expires_at = %s, updated_at = now()", (expires,)
            )
            await _customer_log(
                request,
                cur,
                customer_id,
                "trial_extended",
                "tenant_plan",
                customer_id,
                {"expiresAt": expires.isoformat()},
                {"expiresAt": before["expires_at"].isoformat()},
            )
        await s.log_staff(staff, "trial", tenant, f"{body.days} more days. {body.reason}")
        return await _customer_detail(request, staff, customer_id)


async def _person(cur: AsyncCursor, tenant: dict[str, Any], user_id: str) -> h.StaffPersonOut:
    row = await _one(
        cur,
        "SELECT id, name, email, licence_type, status, is_owner, last_active_at,"
        " coalesce(licence_expires_at <= now(), false) AS licence_expired"
        " FROM platform.users WHERE id = %(id)s",
        {"id": user_id},
    )
    return h.StaffPersonOut(
        customer_id=tenant["id"],
        customer_name=tenant["name"],
        state=STATES[row["status"]],
        role_names=[r["name"] for r in await load_roles(cur, user_id)],
        **{
            k: row[k]
            for k in (
                "id",
                "name",
                "email",
                "licence_type",
                "is_owner",
                "last_active_at",
                "licence_expired",
            )
        },
    )


@router.get("/people", response_model=h.StaffPeople, summary="Find one person by email")
async def people(
    request: Request, claims: ClaimsDep, email: Annotated[str, Query(min_length=3, max_length=254)]
) -> h.StaffPeople:
    """The whole address only: staff can help someone who wrote in, and cannot browse people."""
    async with s.staff_context(request, claims, s.HELP) as staff:
        await staff.cur.execute(
            "SELECT * FROM platform.staff_find_person(%s, %s)", (staff.user_id, email.strip())
        )
        found = [r for r in await staff.cur.fetchall() if r["tenant_id"] != staff.ctx.tenant_id]
        items = []
        for row in found:
            async with s.customer_transaction(request, staff, row["tenant_id"]) as (cur, tenant):
                items.append(await _person(cur, tenant, row["id"]))
                await _customer_log(
                    request, cur, tenant["id"], "staff_lookup", "user", row["id"], {}
                )
            await s.log_staff(staff, "lookup", tenant)
    return h.StaffPeople(items=items)


@router.post(
    "/customers/{customer_id}/people/{user_id}/invite",
    response_model=h.StaffPersonOut,
    summary="Send an invite again",
)
async def invite_again(
    customer_id: str, user_id: str, request: Request, claims: ClaimsDep
) -> h.StaffPersonOut:
    async with s.staff_context(request, claims, s.HELP) as staff:
        async with s.customer_transaction(request, staff, customer_id) as (cur, tenant):
            row = await _one(
                cur,
                "SELECT status, email FROM platform.users WHERE id = %(id)s",
                {"id": user_id},
            )
            if row["status"] != INVITED:
                raise ApiError(409, "not_invited", "This person has already signed in")
            await _identity(request, "resend", email=row["email"])
            await _customer_log(request, cur, customer_id, "resend_invite", "user", user_id, {})
            person = await _person(cur, tenant, user_id)
        await s.log_staff(staff, "invite", tenant)
    return person


RequestGroup = Literal["open", "mine", "unanswered", "closed", "all"]
REQUEST_GROUPS: dict[str, str] = {
    "open": "status <> 'closed'",
    "mine": "status <> 'closed' AND assignee_id = %(me)s",
    "unanswered": "status <> 'closed' AND answered_at IS NULL",
    "closed": "status = 'closed'",
    "all": "true",
}


@router.get("/requests", response_model=h.StaffRequestPage, summary="The support inbox")
async def requests(
    request: Request,
    claims: ClaimsDep,
    group: RequestGroup = "open",
    kind: h.Kind | None = None,
    search: Search = "",
    page: PageNo = 1,
    size: Size = 25,
) -> h.StaffRequestPage:
    async with s.staff_context(request, claims, s.HELP) as staff:
        where = (
            f" WHERE {REQUEST_GROUPS[group]} AND (%(kind)s::text IS NULL OR kind = %(kind)s)"
            " AND (title ILIKE %(like)s OR tenant_name ILIKE %(like)s"
            " OR 'HR-' || number ILIKE %(like)s)"
        )
        params = _params(staff, kind=kind, like=_like(search), size=size, skip=(page - 1) * size)
        counts = await _one(
            staff.cur,
            f"SELECT count(*) FILTER (WHERE {REQUEST_GROUPS['unanswered']}) AS unanswered,"
            f" count(*) FILTER (WHERE {REQUEST_GROUPS['mine']}) AS mine FROM {REQUESTS}",
            params,
        )
        total = await _one(staff.cur, f"SELECT count(*) AS n FROM {REQUESTS}{where}", params)
        await staff.cur.execute(
            # Urgent first, then what nobody has answered, then the oldest.
            f"SELECT * FROM {REQUESTS}{where}"
            " ORDER BY (status = 'closed'), urgent DESC, (answered_at IS NOT NULL),"
            " (status = 'waiting'), CASE WHEN status = 'closed' THEN NULL ELSE created_at END,"
            " updated_at DESC, id LIMIT %(size)s OFFSET %(skip)s",
            params,
        )
        rows = await staff.cur.fetchall()
    return h.StaffRequestPage(items=[_request_row(r) for r in rows], total=total["n"], **counts)


async def _request_detail(
    request: Request, staff: s.StaffContext, customer_id: str, request_id: str
) -> h.StaffRequestDetail:
    row = await _one(
        staff.cur,
        f"SELECT * FROM {REQUESTS} WHERE id = %(id)s AND tenant_id = %(customer)s",
        _params(staff, id=request_id, customer=customer_id),
    )
    about = await _one(
        staff.cur,
        f"SELECT plan_code, health FROM {CUSTOMERS} WHERE id = %(id)s",
        _params(staff, id=customer_id),
    )
    async with s.customer_transaction(request, staff, customer_id) as (cur, _):
        asked = await _one(cur, HELP_SELECT + " WHERE h.id = %(id)s", {"id": request_id})
        messages = await read_messages(cur, request_id)
        roles = [r["name"] for r in await load_roles(cur, asked["user_id"])]
    return h.StaffRequestDetail(
        **_request_row(row).model_dump(),
        page=asked["page"],
        plan=_plan_name(request, about["plan_code"]),
        health=about["health"],
        asked_by_email=asked["asked_by_email"],
        asked_by_roles=roles,
        messages=messages,
        notes=await _notes(staff, "request_id", request_id),
    )


ONE = "/customers/{customer_id}/requests/{request_id}"


@router.get(ONE, response_model=h.StaffRequestDetail, summary="One request")
async def one_request(
    customer_id: str, request_id: str, request: Request, claims: ClaimsDep
) -> h.StaffRequestDetail:
    async with s.staff_context(request, claims, s.HELP) as staff:
        return await _request_detail(request, staff, customer_id, request_id)


@router.patch(ONE, response_model=h.StaffRequestDetail, summary="Status, urgency or who has it")
async def change_request(
    customer_id: str,
    request_id: str,
    body: h.StaffRequestIn,
    request: Request,
    claims: ClaimsDep,
) -> h.StaffRequestDetail:
    sent = body.model_dump(exclude_unset=True)
    if ("status" in sent and sent["status"] is None) or (
        "urgent" in sent and sent["urgent"] is None
    ):
        raise ApiError(422, "missing_value", "Status and urgency need a value")
    async with s.staff_context(request, claims, s.HELP) as staff:
        if sent.get("assignee_id") is not None:
            await _one(
                staff.cur,
                "SELECT user_id FROM platform.staff_members WHERE user_id = %(id)s AND status = 1",
                {"id": sent["assignee_id"]},
            )
        async with s.customer_transaction(request, staff, customer_id) as (cur, tenant):
            before = await _one(
                cur,
                "SELECT number, status, urgent, assignee_id FROM platform.help_requests"
                " WHERE id = %(id)s FOR UPDATE",
                {"id": request_id},
            )
            after = {**before, **sent}
            await cur.execute(
                "UPDATE platform.help_requests SET status = %(status)s, urgent = %(urgent)s,"
                " assignee_id = %(assignee_id)s, updated_at = now(), closed_at = CASE"
                " WHEN %(status)s <> 'closed' THEN NULL ELSE coalesce(closed_at, now()) END"
                " WHERE id = %(id)s",
                {**after, "id": request_id},
            )
            if after["status"] != before["status"]:
                await _customer_log(
                    request,
                    cur,
                    customer_id,
                    "update",
                    "help_request",
                    request_id,
                    {"status": after["status"]},
                    {"status": before["status"]},
                )
        await s.log_staff(
            staff, "request", tenant, f"HR-{before['number']}: {', '.join(sorted(sent))}"
        )
        return await _request_detail(request, staff, customer_id, request_id)


@router.post(ONE + "/messages", response_model=h.StaffRequestDetail, summary="Answer a customer")
async def answer(
    customer_id: str,
    request_id: str,
    body: h.HelpReplyIn,
    request: Request,
    claims: ClaimsDep,
    background: BackgroundTasks,
) -> h.StaffRequestDetail:
    async with s.staff_context(request, claims, s.HELP) as staff:
        # Customers see a first name only.
        name = staff.ctx.user["name"].split()[0]
        async with s.customer_transaction(request, staff, customer_id) as (cur, tenant):
            asked = await _one(
                cur, HELP_SELECT + " WHERE h.id = %(id)s FOR UPDATE OF h", {"id": request_id}
            )
            await cur.execute(
                "INSERT INTO platform.help_messages (id, tenant_id, request_id, staff_name, body)"
                " VALUES (%s, %s, %s, %s, %s)",
                (new_id(), customer_id, request_id, name, body.body),
            )
            await cur.execute(
                "UPDATE platform.help_requests SET status = 'waiting', closed_at = NULL,"
                " answered_at = coalesce(answered_at, now()),"
                " assignee_id = coalesce(assignee_id, %s), updated_at = now() WHERE id = %s",
                (staff.user_id, request_id),
            )
            await _customer_log(request, cur, customer_id, "reply", "help_request", request_id, {})
        await s.log_staff(staff, "answer", tenant, f"HR-{asked['number']}")
        out = await _request_detail(request, staff, customer_id, request_id)
    origin = request.app.state.public_origin
    send_later(
        background,
        request,
        asked["asked_by_email"],
        subject=f"Answer to your GetAudits request HR-{asked['number']}: {asked['title']}",
        text=f"Hello {asked['asked_by']},\n\n{body.body}\n\n{name} from GetAudits\n\n"
        f"Reply here: {origin}/support/requests/{request_id}\n",
    )
    return out


ANNOUNCEMENT = (
    "SELECT id, kind, title, body, audience, starts_at, ends_at, CASE WHEN ends_at <= now()"
    " THEN 'ended' WHEN starts_at > now() THEN 'scheduled' ELSE 'showing' END AS state"
    " FROM platform.announcements"
)


@router.get("/announcements", response_model=h.AnnouncementList, summary="Messages to customers")
async def announcements(request: Request, claims: ClaimsDep) -> h.AnnouncementList:
    async with s.staff_context(request, claims, s.VIEW) as staff:
        await staff.cur.execute(ANNOUNCEMENT + " ORDER BY ends_at DESC, id LIMIT 200")
        rows = await staff.cur.fetchall()
    return h.AnnouncementList(items=[h.AnnouncementOut(**r) for r in rows])


async def _save_announcement(
    staff: s.StaffContext, announcement_id: str, body: h.AnnouncementIn, *, new: bool
) -> h.AnnouncementOut:
    if body.starts_at.tzinfo is None or body.ends_at.tzinfo is None:
        raise ApiError(422, "invalid_date", "Times need a time zone")
    if body.ends_at <= body.starts_at:
        raise ApiError(422, "invalid_date", "It must end after it starts", {"field": "endsAt"})
    values = {**body.model_dump(), "id": announcement_id}
    if new:
        await staff.cur.execute(
            "INSERT INTO platform.announcements (id, kind, title, body, audience, starts_at,"
            " ends_at) VALUES (%(id)s, %(kind)s, %(title)s, %(body)s, %(audience)s,"
            " %(starts_at)s, %(ends_at)s)",
            values,
        )
    else:
        await _one(
            staff.cur,
            "UPDATE platform.announcements SET kind = %(kind)s, title = %(title)s,"
            " body = %(body)s, audience = %(audience)s, starts_at = %(starts_at)s,"
            " ends_at = %(ends_at)s, updated_at = now() WHERE id = %(id)s RETURNING id",
            values,
        )
    await s.log_staff(staff, "announcement", None, body.title)
    return h.AnnouncementOut(
        **await _one(staff.cur, ANNOUNCEMENT + " WHERE id = %(id)s", {"id": announcement_id})
    )


@router.post(
    "/announcements", response_model=h.AnnouncementOut, status_code=201, summary="Tell customers"
)
async def add_announcement(
    body: h.AnnouncementIn, request: Request, claims: ClaimsDep
) -> h.AnnouncementOut:
    async with s.staff_context(request, claims, s.ANNOUNCE) as staff:
        return await _save_announcement(staff, new_id(), body, new=True)


@router.put(
    "/announcements/{announcement_id}", response_model=h.AnnouncementOut, summary="Change a message"
)
async def change_announcement(
    announcement_id: str, body: h.AnnouncementIn, request: Request, claims: ClaimsDep
) -> h.AnnouncementOut:
    async with s.staff_context(request, claims, s.ANNOUNCE) as staff:
        return await _save_announcement(staff, announcement_id, body, new=False)


async def _team(staff: s.StaffContext) -> h.StaffTeam:
    await staff.cur.execute(
        "SELECT m.user_id, u.name, u.email, m.role, m.status = 1 AND u.status <> %s AS active,"
        " u.last_active_at FROM platform.staff_members m"
        " JOIN platform.users u ON u.tenant_id = m.tenant_id AND u.id = m.user_id"
        " ORDER BY (m.status = 1) DESC, lower(u.name)",
        (ARCHIVED,),
    )
    return h.StaffTeam(items=[h.StaffMemberOut(**r) for r in await staff.cur.fetchall()])


@router.get("/team", response_model=h.StaffTeam, summary="Who can open the staff pages")
async def team(request: Request, claims: ClaimsDep) -> h.StaffTeam:
    async with s.staff_context(request, claims, s.HELP) as staff:
        return await _team(staff)


@router.post("/team", response_model=h.StaffTeam, status_code=201, summary="Add someone")
async def add_member(body: h.StaffMemberIn, request: Request, claims: ClaimsDep) -> h.StaffTeam:
    """Someone who is already a user of GetAudits' own organisation."""
    async with s.staff_context(request, claims, s.TEAM) as staff:
        await staff.cur.execute(
            "SELECT id, name FROM platform.users WHERE lower(email) = lower(%s) AND status <> %s",
            (body.email.strip(), ARCHIVED),
        )
        person = await staff.cur.fetchone()
        if person is None:
            raise ApiError(
                422,
                "not_a_user",
                "Add them as a user of your organisation first",
                {"field": "email"},
            )
        await staff.cur.execute(
            "INSERT INTO platform.staff_members (tenant_id, user_id, role) VALUES (%s, %s, %s)"
            " ON CONFLICT DO NOTHING RETURNING user_id",
            (staff.ctx.tenant_id, person["id"], body.role),
        )
        if await staff.cur.fetchone() is None:
            raise ApiError(409, "already_staff", "They are already in the list", {"field": "email"})
        await s.log_staff(staff, "team", None, f"Added {person['name']} as {body.role}")
        return await _team(staff)


@router.patch("/team/{user_id}", response_model=h.StaffTeam, summary="Change a role or access")
async def change_member(
    user_id: str, body: h.StaffMemberChange, request: Request, claims: ClaimsDep
) -> h.StaffTeam:
    async with s.staff_context(request, claims, s.TEAM) as staff:
        if user_id == staff.user_id:
            raise ApiError(409, "yourself", "Ask another product owner to change your own access")
        row = await _one(
            staff.cur,
            "UPDATE platform.staff_members m SET role = coalesce(%(role)s, m.role),"
            " status = CASE WHEN %(active)s::boolean IS NULL THEN m.status WHEN %(active)s THEN 1"
            " ELSE 2 END, updated_at = now() FROM platform.users u"
            " WHERE m.user_id = %(id)s AND u.id = m.user_id"
            " RETURNING u.name, m.role, m.status",
            {"id": user_id, "role": body.role, "active": body.active},
        )
        access = row["role"] if row["status"] == 1 else "no access"
        await s.log_staff(staff, "team", None, f"{row['name']}: {access}")
        return await _team(staff)


@router.get("/log", response_model=h.StaffLogPage, summary="What staff did")
async def staff_log(
    request: Request,
    claims: ClaimsDep,
    search: Search = "",
    page: PageNo = 1,
    size: Size = 25,
) -> h.StaffLogPage:
    async with s.staff_context(request, claims, s.TEAM) as staff:
        where = (
            " WHERE (u.name ILIKE %(like)s OR coalesce(l.customer_name, '') ILIKE %(like)s"
            " OR l.detail ILIKE %(like)s)"
        )
        params = {"like": _like(search), "size": size, "skip": (page - 1) * size}
        total = await _one(
            staff.cur,
            f"SELECT count(*) AS n FROM ({LOG_SELECT}{where}) x",
            params,
        )
        await staff.cur.execute(
            f"{LOG_SELECT}{where} ORDER BY l.at DESC, l.id LIMIT %(size)s OFFSET %(skip)s", params
        )
        rows = await staff.cur.fetchall()
    return h.StaffLogPage(items=[h.StaffLogRow(**r) for r in rows], total=total["n"])
