"""Plans, subscriptions and the read only state (feature 009 T18; FR-009-22 to 24, 33; plan A12,
A19, A20).

The plan catalogue is data, not code: `plans.json` beside this file (022 FR-022-02) holds each
plan's code, name, listed features, Lite and Guest seats and, per billing cycle, the price of one
Full licence and each stage's Razorpay plan id, which `tools/razorpay_setup.py` fills in. A
catalogue given with the Razorpay keys (`billing_plans`, JSON) wins over it. With no keys, or no
Razorpay plan ids for the stage, prices still show and checkout says it is not set up.

A subscription's quantity is the tenant's Full licences. When Razorpay confirms a payment by a
signed webhook, `apply_subscription` sets the tenant's plan, cycle, expiry and seat limits from
the subscription (setting, not adding, so a repeated or reordered webhook changes nothing), and
writes the activity log. Seven days after the plan expires the tenant is read only (A20): every
grant keeps only view and export actions, and billing stays open to the Owner.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from getaudits_shared.activity import write_activity
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from getaudits_platform.features import BY_FEATURE

Cycle = Literal["monthly", "yearly"]
CYCLES: tuple[Cycle, ...] = ("monthly", "yearly")
# Renewals a subscription runs for: ten years either way (Razorpay needs a total count).
TOTAL_COUNT: dict[str, int] = {"monthly": 120, "yearly": 10}
READ_ONLY_AFTER = timedelta(days=7)
# Statuses Razorpay names (research R13); "paused" appears in its webhooks too.
STATUSES = (
    "created",
    "authenticated",
    "active",
    "pending",
    "halted",
    "paused",
    "cancelled",
    "completed",
    "expired",
)
LIVE = ("authenticated", "active", "pending", "halted", "paused")
# What a read only tenant keeps (A20): reading and exporting, nothing that changes data. Portal
# actions read with `view` and `export`; public API keys with `read` (011).
READ_VERBS = ("view", "export", "read")


class PlanCycle(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    # None until the plan is made in this stage's Razorpay account (022 FR-022-09).
    provider_plan_id: str | None = Field(
        default=None, alias="providerPlanId", min_length=1, max_length=64
    )
    # The price of one Full licence for the cycle, in paise, as set in Razorpay; shown only.
    amount_paise: int = Field(alias="amountPaise", ge=0)


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    name: str = Field(min_length=1, max_length=60)
    features: tuple[str, ...] = ()
    # Lite and Guest seats the plan includes; None is no limit.
    lite_seats: int | None = Field(default=None, alias="liteSeats", ge=0)
    guest_seats: int | None = Field(default=None, alias="guestSeats", ge=0)
    cycles: dict[Cycle, PlanCycle]

    @field_validator("features")
    @classmethod
    def _known(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        unknown = [f for f in value if f not in BY_FEATURE]
        if unknown:
            raise ValueError(f"not catalogue features: {', '.join(unknown)}")
        return value


class Catalogue(BaseModel):
    plans: tuple[Plan, ...] = ()

    def plan(self, code: str) -> Plan | None:
        return next((p for p in self.plans if p.code == code), None)

    @property
    def on_sale(self) -> bool:
        """True when Razorpay has every plan and cycle, so no card offers one checkout refuses."""
        ids = [c.provider_plan_id for p in self.plans for c in p.cycles.values()]
        return bool(ids) and all(ids)

    def by_provider_plan(self, provider_plan_id: str) -> tuple[Plan, Cycle] | None:
        for plan in self.plans:
            for cycle, price in plan.cycles.items():
                if provider_plan_id and price.provider_plan_id == provider_plan_id:
                    return plan, cycle
        return None


def parse_catalogue(raw: str | None) -> Catalogue:
    """The catalogue from its JSON (a list of plans); refuses a malformed one at start-up."""
    if not raw or not raw.strip():
        return Catalogue()
    try:
        return Catalogue(plans=tuple(Plan.model_validate(p) for p in json.loads(raw)))
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"billing_plans is not a valid plan catalogue: {exc}") from exc


PLANS_FILE = Path(__file__).with_name("plans.json")
CURRENCY = "INR"


def bundled_catalogue(stage: str, path: Path = PLANS_FILE) -> Catalogue:
    """The repository's catalogue with `stage`'s Razorpay plan ids (022 FR-022-02)."""
    plans = json.loads(path.read_text(encoding="utf-8"))["plans"]
    for plan in plans:
        for price in plan["cycles"].values():
            price["providerPlanId"] = price.pop("providerPlanIds", {}).get(stage) or None
    return parse_catalogue(json.dumps(plans))


TRIAL = "trial"
TRIAL_NAME = "Free trial"


def read_only_from(expires_at: datetime | None, source: str | None = None) -> datetime | None:
    """When the tenant turns read only: a free trial at its end (021 plan A2), any other plan
    seven days after it expired (A20); never without an expiry."""
    if expires_at is None:
        return None
    return expires_at if source == TRIAL else expires_at + READ_ONLY_AFTER


def read_only(expires_at: datetime | None, now: datetime, source: str | None = None) -> bool:
    start = read_only_from(expires_at, source)
    return start is not None and now >= start


async def tenant_read_only(cur: AsyncCursor, now: datetime | None = None) -> bool:
    await cur.execute("SELECT expires_at, source FROM platform.tenant_plans")
    row = await cur.fetchone()
    return read_only(
        row["expires_at"] if row else None,
        now or datetime.now(UTC),
        row["source"] if row else None,
    )


def read_actions(actions: Iterable[str]) -> frozenset[str]:
    """The actions a read only tenant keeps: `...:view`, `...:export` and `...:read`."""
    return frozenset(a for a in actions if a.rsplit(":", 1)[-1] in READ_VERBS)


def read_grants(grants: Mapping[str, Iterable[str]]) -> dict[str, frozenset[str]]:
    kept = {feature: read_actions(actions) for feature, actions in grants.items()}
    return {feature: actions for feature, actions in kept.items() if actions}


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_text(at: datetime, date_format: str) -> str:
    """A UTC day in the tenant's date format (FR-009-20), as the UI kit writes it."""
    d, m, y = at.day, at.month, at.year
    if date_format == "DD/MM/YYYY":
        return f"{d:02d}/{m:02d}/{y}"
    if date_format == "MM/DD/YYYY":
        return f"{m:02d}/{d:02d}/{y}"
    if date_format == "YYYY-MM-DD":
        return f"{y}-{m:02d}-{d:02d}"
    return f"{d} {MONTHS[m - 1]} {y}"


def renewal_notice(
    plan: Mapping[str, Any] | None, *, owner: bool, date_format: str, now: datetime
) -> str | None:
    """The host's renewal banner (FR-009-33), written here so the host stays within its size
    budget: everyone sees that the account is read only; the Owner also sees a failed renewal
    and a plan that has ended."""
    if plan is None:
        return None
    expires = plan["expires_at"]
    if plan.get("source") == TRIAL and expires is not None:
        return _trial_notice(expires, owner=owner, date_format=date_format, now=now)
    if read_only(expires, now):
        then = "Renew in Billing." if owner else "Ask the account Owner to renew."
        ended = day_text(expires, date_format)
        return f"This account is read only: the plan ended on {ended}. {then}"
    if not owner:
        return None
    if plan["payment_state"] != "ok":
        return (
            "The last renewal payment did not go through. Razorpay tries again; check it in"
            " Billing."
        )
    if expires is not None and expires <= now:
        return (
            f"The plan ended on {day_text(expires, date_format)}. The account becomes read only on"
            f" {day_text(expires + READ_ONLY_AFTER, date_format)}. Renew in Billing."
        )
    return None


def _trial_notice(expires: datetime, *, owner: bool, date_format: str, now: datetime) -> str | None:
    """021 FR-021-05, 06: the Owner sees the days left; at the end everyone sees it is read only."""
    if now >= expires:
        then = "Choose a plan in Billing." if owner else "Ask the account Owner to choose a plan."
        ended = day_text(expires, date_format)
        return f"This account is read only: the free trial ended on {ended}. {then}"
    if not owner:
        return None
    left = max(1, -(-(expires - now) // timedelta(days=1)))
    days = "1 day" if left == 1 else f"{left} days"
    return f"Free trial: {days} left. Choose a plan in Billing."


async def read_plan(cur: AsyncCursor) -> dict[str, Any] | None:
    await cur.execute(
        "SELECT plan_code, cycle, expires_at, source, subscription_id, payment_state, updated_at"
        " FROM platform.tenant_plans"
    )
    return await cur.fetchone()


async def read_seats(cur: AsyncCursor) -> dict[str, int | None]:
    await cur.execute("SELECT licence_type, seats FROM platform.licence_seats")
    limits: dict[str, int | None] = {"FULL": None, "LITE": None, "GUEST": None}
    for row in await cur.fetchall():
        limits[row["licence_type"]] = row["seats"]
    return limits


async def set_seats(cur: AsyncCursor, tenant_id: str, tier: str, seats: int | None) -> None:
    # None stores no limit (a NULL limit); nothing is deleted (Article 4).
    await cur.execute(
        "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats) VALUES (%s, %s, %s)"
        " ON CONFLICT (tenant_id, licence_type) DO UPDATE SET seats = excluded.seats,"
        " updated_at = now()",
        (tenant_id, tier, seats),
    )


def _at(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if isinstance(value, int | float) else None


async def record_event(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    event_id: str,
    event: str,
    provider_subscription_id: str | None,
    payload: dict[str, Any],
) -> bool:
    """Stores the webhook once; False when this event id was applied before (FR-009-23)."""
    from psycopg.types.json import Jsonb

    await cur.execute(
        "INSERT INTO platform.payment_events (tenant_id, event_id, event,"
        " provider_subscription_id, payload) VALUES (%s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, event_id) DO NOTHING RETURNING event_id",
        (tenant_id, event_id, event, provider_subscription_id, Jsonb(payload)),
    )
    return await cur.fetchone() is not None


def _plan_view(plan: Mapping[str, Any] | None, seats: Mapping[str, int | None]) -> dict[str, Any]:
    plan = plan or {}
    return {
        "planCode": plan.get("plan_code"),
        "cycle": plan.get("cycle"),
        "expiresAt": plan["expires_at"].isoformat() if plan.get("expires_at") else None,
        "paymentState": plan.get("payment_state"),
        "seats": dict(seats),
    }


async def _replaced(
    cur: AsyncCursor, plan: Mapping[str, Any] | None, row: Mapping[str, Any]
) -> bool:
    """True when the tenant's plan follows a subscription created after this one."""
    if plan is None or not plan["subscription_id"]:
        return False
    await cur.execute(
        "SELECT created_at FROM platform.subscriptions WHERE id = %s", (plan["subscription_id"],)
    )
    holder = await cur.fetchone()
    return holder is not None and holder["created_at"] > row["created_at"]


async def apply_subscription(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    entity: Mapping[str, Any],
    event: str,
    catalogue: Catalogue,
    request_id: str,
) -> list[str]:
    """Applies one subscription entity from a webhook; returns provider ids to cancel.

    The row's status, quantity, plan and period end follow the entity. When the subscription is
    active its plan becomes the tenant's: plan, cycle, expiry (never moved back), Full seats from
    the quantity and Lite and Guest seats from the plan. Pending and halted mark the payment as
    failing. Any other live subscription of the tenant is then superseded and returned to cancel.
    A late activation of a subscription a newer one replaced changes nothing and is returned to
    cancel.
    """
    provider_id = str(entity.get("id") or "")
    await cur.execute(
        "SELECT * FROM platform.subscriptions WHERE provider_id = %s FOR UPDATE", (provider_id,)
    )
    row = await cur.fetchone()
    if row is None:
        return []
    status = str(entity.get("status") or row["status"])
    if status not in STATUSES:
        status = row["status"]
    mapped = catalogue.by_provider_plan(str(entity.get("plan_id") or ""))
    plan_code, cycle = (mapped[0].code, mapped[1]) if mapped else (row["plan_code"], row["cycle"])
    quantity = entity.get("quantity")
    quantity = quantity if isinstance(quantity, int) and quantity > 0 else row["full_licences"]
    current_end = _at(entity.get("current_end")) or row["current_end"]
    await cur.execute(
        "UPDATE platform.subscriptions SET status = %s, plan_code = %s, cycle = %s,"
        " full_licences = %s, current_end = %s, updated_at = now() WHERE id = %s",
        (status, plan_code, cycle, quantity, current_end, row["id"]),
    )
    plan_before = await read_plan(cur)
    is_current = plan_before is not None and plan_before["subscription_id"] == row["id"]
    if status == "active" and not is_current and await _replaced(cur, plan_before, row):
        # A late webhook for a subscription a newer one already replaced: the newer one keeps
        # the plan, and this one is cancelled again (CodeAnt on #418).
        return [provider_id]

    if status == "active":
        seats_before = await read_seats(cur)
        expires = current_end
        if plan_before is not None and plan_before["expires_at"] and expires:
            expires = max(expires, plan_before["expires_at"])
        await cur.execute(
            "INSERT INTO platform.tenant_plans (tenant_id, plan_code, cycle, expires_at, source,"
            " subscription_id, payment_state, updated_at) VALUES (%s, %s, %s, %s, 'provider', %s,"
            " 'ok', now()) ON CONFLICT (tenant_id) DO UPDATE SET plan_code = excluded.plan_code,"
            " cycle = excluded.cycle, expires_at = excluded.expires_at, source = 'provider',"
            " subscription_id = excluded.subscription_id, payment_state = 'ok',"
            " updated_at = now(), updated_by = NULL",
            (tenant_id, plan_code, cycle, expires, row["id"]),
        )
        plan = catalogue.plan(plan_code)
        await set_seats(cur, tenant_id, "FULL", quantity)
        if plan is not None:
            await set_seats(cur, tenant_id, "LITE", plan.lite_seats)
            await set_seats(cur, tenant_id, "GUEST", plan.guest_seats)
        after = _plan_view(await read_plan(cur), await read_seats(cur))
        before = _plan_view(plan_before, seats_before)
        if after != before:
            await write_activity(
                cur,
                tenant_id=tenant_id,
                user_id=None,
                action="plan_applied",
                entity_type="subscription",
                entity_id=row["id"],
                before=before,
                after={**after, "event": event},
                request_id=request_id,
                user_name="Razorpay",
            )
        await cur.execute(
            "SELECT provider_id FROM platform.subscriptions WHERE id <> %s AND status = ANY(%s)",
            (row["id"], list(LIVE)),
        )
        return [r["provider_id"] for r in await cur.fetchall()]

    if is_current and status in ("pending", "halted"):
        state = "failing" if status == "pending" else "halted"
        if plan_before["payment_state"] != state:
            await cur.execute(
                "UPDATE platform.tenant_plans SET payment_state = %s, updated_at = now()", (state,)
            )
            await write_activity(
                cur,
                tenant_id=tenant_id,
                user_id=None,
                action="payment_" + state,
                entity_type="subscription",
                entity_id=row["id"],
                before={"paymentState": plan_before["payment_state"]},
                after={"paymentState": state, "event": event},
                request_id=request_id,
                user_name="Razorpay",
            )
    return []


async def start_subscription(
    cur: AsyncCursor,
    *,
    tenant_id: str,
    user_id: str,
    plan: Plan,
    cycle: Cycle,
    full_licences: int,
    entity: Mapping[str, Any],
    request_id: str,
) -> dict[str, Any]:
    """Stores a subscription Razorpay just created, waiting for its checkout."""
    row_id = new_id()
    await cur.execute(
        "INSERT INTO platform.subscriptions (id, tenant_id, provider_id, plan_code, cycle,"
        " full_licences, status, checkout_url, requested_by) VALUES (%s, %s, %s, %s, %s, %s,"
        " 'created', %s, %s) RETURNING *",
        (
            row_id,
            tenant_id,
            str(entity["id"]),
            plan.code,
            cycle,
            full_licences,
            str(entity.get("short_url") or ""),
            user_id,
        ),
    )
    row = await cur.fetchone()
    await write_activity(
        cur,
        tenant_id=tenant_id,
        user_id=user_id,
        action="checkout_start",
        entity_type="subscription",
        entity_id=row_id,
        before=None,
        after={"planCode": plan.code, "cycle": cycle, "fullLicences": full_licences},
        request_id=request_id,
    )
    return row
