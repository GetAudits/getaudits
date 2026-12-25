"""`/api/platform/billing...` (feature 009 T18; FR-009-22 to 24, 33, 34; BR-009-04; plan A12, A19,
A20).

Everything but the webhook is for the tenant's Owner only, and stays open while the tenant is
read only so the Owner can pay. Checkout never takes card, UPI or bank details: it returns
Razorpay's hosted checkout page (a new subscription), or, when the tenant already has an active
subscription Razorpay can change, changes it there (Razorpay charges or refunds the difference).
Nothing changes in GetAudits until Razorpay confirms by a signed webhook.

The webhook has no sign-in: its signature (HMAC SHA-256 of the raw body with the webhook secret)
is the check, and a bad one is refused. Each event id is applied once (`payment_events`). The
tenant comes from the subscription's notes, set when GetAudits created it.
"""

import csv
import io
import json
import logging
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import JSONResponse
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.mail import Email

from getaudits_platform.billing import (
    TOTAL_COUNT,
    TRIAL,
    TRIAL_NAME,
    Plan,
    apply_subscription,
    read_only,
    read_only_from,
    read_plan,
    read_seats,
    record_event,
    start_subscription,
)
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.features import BY_FEATURE
from getaudits_platform.razorpay import ProviderError, signature_ok
from getaudits_platform.repo import users as users_repo
from getaudits_platform.schemas.billing import (
    BillingOut,
    BillingProfileIn,
    BillingProfileOut,
    BillingSeatsOut,
    CheckoutIn,
    CheckoutOut,
    InvoiceOut,
    InvoicesOut,
    PlanFeature,
    PlanOut,
    PlanPrice,
    SupportIn,
    SupportOut,
)
from getaudits_platform.settings import BillingSetup

log = logging.getLogger(__name__)
router = APIRouter(tags=["billing"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
TIERS = ("FULL", "LITE", "GUEST")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")
# Invoices are read for the tenant's most recent subscriptions (each has its own list).
INVOICE_SUBSCRIPTIONS = 10
PROFILE_COLUMNS = (
    "legal_name, email, address_line1, address_line2, city, state, postcode, country, gstin,"
    " updated_at"
)


def _setup(request: Request) -> BillingSetup:
    return request.app.state.billing


def _owner(ctx: RequestContext) -> None:
    if not ctx.user.get("is_owner"):
        raise ApiError(403, "owner_only", "Only the account Owner can see and change billing")


def _plan_name(plan: Plan | None, row: Mapping[str, Any] | None) -> str | None:
    """The catalogue's name for the plan; a free trial is "Free trial" (021 FR-021-05)."""
    if row is None:
        return None
    if row["source"] == TRIAL:
        return TRIAL_NAME
    return plan.name if plan else row["plan_code"]


def _features(plan: Plan | None) -> list[PlanFeature]:
    if plan is None:
        return []
    return [PlanFeature(feature=f, label=BY_FEATURE[f].label) for f in plan.features]


def plan_out(plan: Plan) -> PlanOut:
    return PlanOut(
        code=plan.code,
        name=plan.name,
        features=_features(plan),
        lite_seats=plan.lite_seats,
        guest_seats=plan.guest_seats,
        prices=[
            PlanPrice(cycle=cycle, amount_paise=price.amount_paise)
            for cycle, price in sorted(plan.cycles.items())
        ],
    )


async def _profile(ctx: RequestContext) -> dict[str, Any] | None:
    await ctx.cur.execute(f"SELECT {PROFILE_COLUMNS} FROM platform.billing_profiles")  # noqa: S608  (fixed text)
    return await ctx.cur.fetchone()


async def _billing(ctx: RequestContext, setup: BillingSetup) -> BillingOut:
    now = datetime.now(UTC)
    plan_row = await read_plan(ctx.cur)
    plan = setup.catalogue.plan(plan_row["plan_code"]) if plan_row else None
    limits = await read_seats(ctx.cur)
    used = await users_repo.seats_used(ctx.cur)
    await ctx.cur.execute(
        "SELECT checkout_url FROM platform.subscriptions WHERE status = 'created'"
        " AND checkout_url <> '' ORDER BY created_at DESC LIMIT 1"
    )
    pending = await ctx.cur.fetchone()
    renewal = None
    if plan is not None and plan_row["cycle"] in plan.cycles and limits["FULL"] is not None:
        renewal = plan.cycles[plan_row["cycle"]].amount_paise * limits["FULL"]
    expires = plan_row["expires_at"] if plan_row else None
    source = plan_row["source"] if plan_row else None
    profile = await _profile(ctx)
    return BillingOut(
        plan_code=plan_row["plan_code"] if plan_row else None,
        plan_name=_plan_name(plan, plan_row),
        cycle=plan_row["cycle"] if plan_row else None,
        expires_at=expires,
        renewal_amount_paise=renewal,
        payment_state=plan_row["payment_state"] if plan_row else "ok",
        source=plan_row["source"] if plan_row else None,
        read_only=read_only(expires, now, source),
        read_only_from=read_only_from(expires, source),
        seats=[
            BillingSeatsOut(licence_type=t, used=used.get(t, 0), limit=limits[t]) for t in TIERS
        ],
        features=_features(plan),
        checkout_available=setup.provider is not None and setup.catalogue.on_sale,
        pending_checkout_url=pending["checkout_url"] if pending else None,
        profile=BillingProfileOut(**profile) if profile else None,
    )


@router.get("/billing", response_model=BillingOut, summary="The plan, licences and renewal")
async def get_billing(request: Request, claims: ClaimsDep) -> BillingOut:
    async with request_context(request, claims) as ctx:
        _owner(ctx)
        return await _billing(ctx, _setup(request))


@router.get("/billing/plans", response_model=list[PlanOut], summary="Plans that can be bought")
async def list_plans(request: Request, claims: ClaimsDep) -> list[PlanOut]:
    async with request_context(request, claims) as ctx:
        _owner(ctx)
    return [plan_out(p) for p in _setup(request).catalogue.plans]


@router.put(
    "/billing/profile",
    response_model=BillingProfileOut,
    summary="Save the billing address and GSTIN sent with invoices",
)
async def put_profile(
    body: BillingProfileIn, request: Request, claims: ClaimsDep
) -> BillingProfileOut:
    async with request_context(request, claims) as ctx:
        _owner(ctx)
        before = await _profile(ctx)
        values = body.model_dump()
        await ctx.cur.execute(
            "INSERT INTO platform.billing_profiles (tenant_id, legal_name, email, address_line1,"
            " address_line2, city, state, postcode, country, gstin, updated_at, updated_by)"
            " VALUES (%(tenant)s, %(legal_name)s, %(email)s, %(address_line1)s,"
            " %(address_line2)s, %(city)s, %(state)s, %(postcode)s, %(country)s, %(gstin)s,"
            " now(), %(user)s) ON CONFLICT (tenant_id) DO UPDATE SET"
            " legal_name = excluded.legal_name, email = excluded.email,"
            " address_line1 = excluded.address_line1, address_line2 = excluded.address_line2,"
            " city = excluded.city, state = excluded.state, postcode = excluded.postcode,"
            " country = excluded.country, gstin = excluded.gstin, updated_at = now(),"
            " updated_by = excluded.updated_by",
            {**values, "tenant": ctx.tenant_id, "user": ctx.user["id"]},
        )
        after = await _profile(ctx)
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            action="update" if before else "create",
            entity_type="billing_profile",
            entity_id=ctx.tenant_id,
            before={k: v for k, v in (before or {}).items() if k != "updated_at"} or None,
            after={k: v for k, v in after.items() if k != "updated_at"},
            request_id=ctx.request_id,
        )
        return BillingProfileOut(**after)


def _notes(
    ctx: RequestContext, plan: Plan, body: CheckoutIn, profile: dict[str, Any] | None
) -> dict[str, str]:
    """What Razorpay keeps with the subscription: the tenant (the webhook's key) and the billing
    details for invoices. Razorpay allows 15 notes of up to 512 characters."""
    notes = {
        "tenant_id": ctx.tenant_id,
        "plan_code": plan.code,
        "cycle": body.cycle,
    }
    if profile:
        address = ", ".join(
            p
            for p in (
                profile["address_line1"],
                profile["address_line2"],
                profile["city"],
                profile["state"],
                profile["postcode"],
                profile["country"],
            )
            if p
        )
        notes.update(
            {
                "billing_name": profile["legal_name"],
                "billing_email": profile["email"],
                "billing_address": address[:512],
            }
        )
        if profile["gstin"]:
            notes["gstin"] = profile["gstin"]
    return notes


def _provider_failure(exc: ProviderError) -> ApiError:
    if exc.refused:
        return ApiError(
            422, "provider_refused", f"The payment provider refused the change: {exc.description}"
        )
    return ApiError(503, "provider_unavailable", "The payment provider did not answer. Try again.")


@router.post(
    "/billing/checkout",
    response_model=CheckoutOut,
    summary="Change plan or licences through Razorpay (hosted checkout or a change it charges)",
)
async def checkout(body: CheckoutIn, request: Request, claims: ClaimsDep) -> CheckoutOut:
    setup = _setup(request)
    async with request_context(request, claims) as ctx:
        _owner(ctx)
        if setup.provider is None:
            raise ApiError(
                409, "checkout_not_set_up", "Payments are not set up here. Contact support."
            )
        plan = setup.catalogue.plan(body.plan_code)
        if plan is None or body.cycle not in plan.cycles:
            raise ApiError(422, "unknown_plan", "That plan and billing cycle cannot be bought")
        used = (await users_repo.seats_used(ctx.cur)).get("FULL", 0)
        if body.full_licences < used:
            raise ApiError(
                422,
                "below_used",
                f"{used} Full licences are in use; archive users or keep at least {used}.",
                {"field": "fullLicences", "used": used},
            )
        price = plan.cycles[body.cycle]
        if price.provider_plan_id is None:
            raise ApiError(
                409, "checkout_not_set_up", "This plan cannot be bought here yet. Contact support."
            )
        await ctx.cur.execute(
            "SELECT * FROM platform.subscriptions WHERE status IN ('authenticated', 'active')"
            " ORDER BY updated_at DESC LIMIT 1"
        )
        live = await ctx.cur.fetchone()
        if live is not None:
            try:
                await setup.provider.update_subscription(
                    live["provider_id"], plan_id=price.provider_plan_id, quantity=body.full_licences
                )
            except ProviderError as exc:
                if not exc.refused:
                    raise _provider_failure(exc) from exc
                # UPI and eMandate subscriptions cannot be changed: a new checkout replaces it.
            else:
                await write_activity(
                    ctx.cur,
                    tenant_id=ctx.tenant_id,
                    user_id=ctx.user["id"],
                    action="change_requested",
                    entity_type="subscription",
                    entity_id=live["id"],
                    before={
                        "planCode": live["plan_code"],
                        "cycle": live["cycle"],
                        "fullLicences": live["full_licences"],
                    },
                    after={
                        "planCode": plan.code,
                        "cycle": body.cycle,
                        "fullLicences": body.full_licences,
                    },
                    request_id=ctx.request_id,
                )
                return CheckoutOut(mode="updated", checkout_url=None)
        try:
            entity = await setup.provider.create_subscription(
                plan_id=price.provider_plan_id,
                quantity=body.full_licences,
                total_count=TOTAL_COUNT[body.cycle],
                notes=_notes(ctx, plan, body, await _profile(ctx)),
            )
        except ProviderError as exc:
            raise _provider_failure(exc) from exc
        if not entity.get("id") or not entity.get("short_url"):
            raise ApiError(
                503, "provider_unavailable", "The payment provider gave no checkout page"
            )
        row = await start_subscription(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            plan=plan,
            cycle=body.cycle,
            full_licences=body.full_licences,
            entity=entity,
            request_id=ctx.request_id,
        )
        return CheckoutOut(mode="checkout", checkout_url=row["checkout_url"])


def _invoice(item: dict[str, Any]) -> InvoiceOut:
    date = item.get("date") or item.get("issued_at")
    lines = item.get("line_items") or []
    description = item.get("description") or (lines[0].get("name") if lines else "") or ""
    return InvoiceOut(
        id=str(item.get("id") or ""),
        date=datetime.fromtimestamp(int(date), UTC) if isinstance(date, int | float) else None,
        description=str(description)[:200],
        amount_paise=int(item.get("amount") or 0),
        currency=str(item.get("currency") or "INR"),
        status=str(item.get("status") or ""),
        url=item.get("short_url") or None,
    )


async def _invoices(request: Request, claims: Claims) -> list[InvoiceOut]:
    setup = _setup(request)
    async with request_context(request, claims) as ctx:
        _owner(ctx)
        await ctx.cur.execute(
            "SELECT provider_id FROM platform.subscriptions WHERE status <> 'created'"
            " ORDER BY created_at DESC LIMIT %s",
            (INVOICE_SUBSCRIPTIONS,),
        )
        ids = [r["provider_id"] for r in await ctx.cur.fetchall()]
    if not ids or setup.provider is None:
        return []
    items: list[InvoiceOut] = []
    try:
        for provider_id in ids:
            items.extend(_invoice(i) for i in await setup.provider.invoices(provider_id))
    except ProviderError as exc:
        raise _provider_failure(exc) from exc
    oldest = datetime.min.replace(tzinfo=UTC)
    return sorted(items, key=lambda i: (i.date or oldest, i.id), reverse=True)


@router.get("/billing/invoices", response_model=InvoicesOut, summary="Invoices from Razorpay")
async def list_invoices(request: Request, claims: ClaimsDep) -> InvoicesOut:
    return InvoicesOut(items=await _invoices(request, claims))


def _cell(value: str) -> str:
    # A spreadsheet must not run a cell as a formula.
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get(
    "/billing/invoices/csv",
    summary="Every invoice as CSV",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
async def export_invoices(request: Request, claims: ClaimsDep) -> Response:
    items = await _invoices(request, claims)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Invoice", "Date", "Description", "Amount", "Currency", "Status", "Link"])
    for i in items:
        writer.writerow(
            [
                _cell(i.id),
                i.date.date().isoformat() if i.date else "",
                _cell(i.description),
                f"{i.amount_paise / 100:.2f}",
                i.currency,
                _cell(i.status),
                i.url or "",
            ]
        )
    return Response(
        content="\ufeff" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="getaudits-invoices.csv"'},
    )


def _send_support(request: Request, lines: list[str]) -> None:
    mail = request.app.state.mail
    address = request.app.state.support_email
    try:
        mail.send(
            Email(
                to=address,
                subject="GetAudits billing question",
                text="\n".join(lines),
                tags={"kind": "billing_support"},
            )
        )
    except Exception:
        log.exception("billing support email was not sent")


def _plan_line(setup: BillingSetup, plan_row: dict[str, Any] | None) -> str:
    if plan_row is None:
        return "none"
    plan = setup.catalogue.plan(plan_row["plan_code"])
    expires = plan_row["expires_at"].date().isoformat() if plan_row["expires_at"] else "never"
    name = plan.name if plan else plan_row["plan_code"]
    return f"{name}, {plan_row['cycle'] or 'no cycle'}, expires {expires}"


@router.post("/billing/support", response_model=SupportOut, summary="Contact support")
async def contact_support(
    body: SupportIn, request: Request, claims: ClaimsDep, background: BackgroundTasks
) -> SupportOut:
    setup = _setup(request)
    async with request_context(request, claims) as ctx:
        _owner(ctx)
        await ctx.cur.execute(
            "SELECT name, code FROM platform.tenants WHERE id = %s", (ctx.tenant_id,)
        )
        tenant = await ctx.cur.fetchone()
        plan_row = await read_plan(ctx.cur)
    if request.app.state.mail is None or not request.app.state.support_email:
        return SupportOut(sent=False)
    lines = [
        f"Tenant: {tenant['name']} ({tenant['code']}, {ctx.tenant_id})",
        f"From: {ctx.user['name']} <{ctx.user.get('email') or 'no email'}>",
        f"Plan: {_plan_line(setup, plan_row)}",
        "",
        body.message,
    ]
    # After the response: the message goes only when the request has finished.
    background.add_task(_send_support, request, lines)
    return SupportOut(sent=True)


def _tenant_of(event: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    payload = event.get("payload") or {}
    subscription = (payload.get("subscription") or {}).get("entity")
    payment = (payload.get("payment") or {}).get("entity")
    for entity in (subscription, payment):
        notes = (entity or {}).get("notes")
        tenant = notes.get("tenant_id") if isinstance(notes, dict) else None
        if isinstance(tenant, str) and _HEX32.fullmatch(tenant):
            return tenant, subscription
    return None, subscription


@router.post(
    "/billing/webhook",
    summary="Razorpay webhook (signed; no sign-in)",
    responses={400: {"description": "Bad signature or body"}},
)
async def webhook(request: Request) -> JSONResponse:
    setup = _setup(request)
    if not setup.webhook_secret:
        raise ApiError(503, "webhook_not_set_up", "Payments are not set up here")
    raw = await request.body()
    if not signature_ok(raw, request.headers.get("x-razorpay-signature"), setup.webhook_secret):
        raise ApiError(400, "bad_signature", "The webhook signature does not match")
    try:
        event = json.loads(raw)
    except ValueError as exc:
        raise ApiError(400, "bad_body", "The webhook body is not JSON") from exc
    event_id = request.headers.get("x-razorpay-event-id") or ""
    name = str(event.get("event") or "")
    if not event_id or not name or len(event_id) > 100:
        raise ApiError(400, "bad_body", "The webhook has no event id or name")
    tenant_id, subscription = _tenant_of(event)
    if tenant_id is None:
        # Not one of ours (another integration on the same account): nothing to apply.
        return JSONResponse({"status": "ignored"})
    to_cancel: list[str] = []
    async with tenant_transaction(request.app.state.pool, tenant_id) as cur:
        new = await record_event(
            cur,
            tenant_id=tenant_id,
            event_id=event_id,
            event=name,
            provider_subscription_id=(subscription or {}).get("id"),
            payload=event,
        )
        if not new:
            return JSONResponse({"status": "duplicate"})
        if subscription and name.startswith("subscription."):
            to_cancel = await apply_subscription(
                cur,
                tenant_id=tenant_id,
                entity=subscription,
                event=name,
                catalogue=setup.catalogue,
                request_id=f"razorpay:{event_id}",
            )
    await _supersede(request, setup, tenant_id, to_cancel)
    return JSONResponse({"status": "applied"})


async def _supersede(
    request: Request, setup: BillingSetup, tenant_id: str, provider_ids: list[str]
) -> None:
    """Ends subscriptions a newer active one replaced, so they stop charging. A failure is
    logged in the activity log for support; Razorpay's own webhook records the end."""
    if setup.provider is None:
        return
    for provider_id in provider_ids:
        try:
            await setup.provider.cancel_subscription(provider_id)
        except ProviderError as exc:
            log.error("superseded subscription %s was not cancelled: %s", provider_id, exc)
            async with tenant_transaction(request.app.state.pool, tenant_id) as cur:
                await cur.execute(
                    "SELECT id FROM platform.subscriptions WHERE provider_id = %s", (provider_id,)
                )
                row = await cur.fetchone()
                if row is not None:
                    await write_activity(
                        cur,
                        tenant_id=tenant_id,
                        user_id=None,
                        action="cancel_failed",
                        entity_type="subscription",
                        entity_id=row["id"],
                        before=None,
                        after={"providerId": provider_id, "error": exc.code},
                        request_id="razorpay",
                        user_name="Razorpay",
                    )
