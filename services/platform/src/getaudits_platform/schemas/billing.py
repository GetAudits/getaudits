"""Billing (feature 009 T18; FR-009-22 to 24, 33, 34; plan A12, A19, A20). Amounts are in paise."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from getaudits_platform.schemas.base import ApiModel

Cycle = Literal["monthly", "yearly"]
PaymentState = Literal["ok", "failing", "halted"]


class PlanPrice(ApiModel):
    cycle: Cycle
    # One Full licence for the cycle, in paise, before tax.
    amount_paise: int


class PlanFeature(ApiModel):
    feature: str
    label: str


class PlanOut(ApiModel):
    code: str
    name: str
    features: list[PlanFeature]
    # Lite and Guest seats the plan includes; null is no limit.
    lite_seats: int | None
    guest_seats: int | None
    prices: list[PlanPrice]


class PricingOut(ApiModel):
    """What anyone may see before signing up (022). Amounts are in paise, before GST."""

    currency: Literal["INR"]
    plans: list[PlanOut]


class BillingSeatsOut(ApiModel):
    licence_type: Literal["FULL", "LITE", "GUEST"]
    used: int
    # null is no limit.
    limit: int | None


class BillingProfileIn(ApiModel):
    legal_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s<>,;]+@[^@\s<>,;]+$")
    address_line1: str = Field(min_length=1, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    postcode: str = Field(pattern=r"^[0-9A-Za-z -]{3,12}$")
    country: str = Field(default="IN", pattern=r"^[A-Z]{2}$")
    # Indian GST number, optional: 2 digits then 13 letters or digits.
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z0-9]{13}$")


class BillingProfileOut(BillingProfileIn):
    updated_at: datetime


class BillingOut(ApiModel):
    # The plan in force: from a confirmed payment, or set by support for invoiced customers.
    plan_code: str | None
    plan_name: str | None
    cycle: Cycle | None
    expires_at: datetime | None
    # Amount of the next renewal in paise: Full licences times the plan's price for the cycle.
    renewal_amount_paise: int | None
    payment_state: PaymentState
    source: Literal["provider", "support", "trial"] | None
    read_only: bool
    # Seven days after expiry the tenant becomes read only (A20); null without an expiry.
    read_only_from: datetime | None
    seats: list[BillingSeatsOut]
    features: list[PlanFeature]
    # False when this environment has no Razorpay keys or plans: checkout is then off.
    checkout_available: bool
    # A checkout started and not paid yet, so the page can offer it again.
    pending_checkout_url: str | None
    profile: BillingProfileOut | None


class CheckoutIn(ApiModel):
    plan_code: str = Field(min_length=1, max_length=40)
    cycle: Cycle
    full_licences: int = Field(ge=1, le=10000)


class CheckoutOut(ApiModel):
    # "checkout": open `checkout_url` to pay. "updated": Razorpay changed the subscription and
    # charges or refunds the difference; the change shows when it confirms by webhook.
    mode: Literal["checkout", "updated"]
    checkout_url: str | None


class InvoiceOut(ApiModel):
    id: str
    date: datetime | None
    description: str
    amount_paise: int
    currency: str
    status: str
    # Razorpay's page for the invoice, where it can be downloaded.
    url: str | None


class InvoicesOut(ApiModel):
    items: list[InvoiceOut]


class SupportIn(ApiModel):
    message: str = Field(min_length=1, max_length=2000)


class SupportOut(ApiModel):
    # False when no support address or mail is set up here; the page then shows the address.
    sent: bool


class MeBilling(ApiModel):
    """What the host needs for the renewal banner and the read only notice (FR-009-33)."""

    expires_at: datetime | None
    payment_state: PaymentState
    read_only: bool
    # The banner text for this person, in the tenant's date format; null when there is none.
    notice: str | None = None
    # On a free trial, or after one with no plan chosen (022 FR-022-04).
    trial: bool = False
