"""Help requests, announcements and the staff console (feature 027)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from getaudits_platform.schemas.base import ApiModel

Kind = Literal["how_to", "fault", "billing", "account", "idea"]
RequestStatus = Literal["open", "waiting", "closed"]
Role = Literal["support", "support_lead", "product_owner"]
Health = Literal["healthy", "at_risk", "payment", "trial", "trial_quiet", "trial_ended"]
Audience = Literal["everyone", "owners", "trials"]
AnnouncementKind = Literal["new", "planned", "problem"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class HelpRequestIn(ApiModel):
    kind: Kind
    title: Title
    body: Body
    # The page the person was on, so support need not ask.
    page: str | None = Field(default=None, max_length=200)


class HelpReplyIn(ApiModel):
    body: Body


class HelpRequestOut(ApiModel):
    id: str
    number: int
    kind: Kind
    title: str
    status: RequestStatus
    asked_by: str
    created_at: datetime
    updated_at: datetime


class HelpMessageOut(ApiModel):
    id: str
    author: str
    from_staff: bool
    body: str
    at: datetime


class HelpRequestDetail(HelpRequestOut):
    page: str | None
    messages: list[HelpMessageOut]


class HelpRequestPage(ApiModel):
    items: list[HelpRequestOut]
    total: int


class MeAnnouncement(ApiModel):
    id: str
    kind: AnnouncementKind
    title: str
    body: str


class StaffTotals(ApiModel):
    organisations: int
    paying: int
    trials: int
    active_this_week: int


class StaffHelpTotals(ApiModel):
    open: int
    unanswered: int
    closed_this_week: int
    # Half of the first answers of the last 30 days came faster than this; null with none.
    first_answer_minutes: int | None


class StaffCustomerRow(ApiModel):
    id: str
    name: str
    code: str
    plan: str | None
    trial: bool
    expires_at: datetime | None
    people: int
    # null is no limit.
    licences: int | None
    last_active_at: datetime | None
    open_requests: int
    health: Health
    created_at: datetime


class StaffOverview(ApiModel):
    totals: StaffTotals
    help: StaffHelpTotals
    # What needs a decision, the most pressing first.
    look_at: list[StaffCustomerRow]
    # Organisations that joined in each of the last six months, oldest first.
    joined: list["MonthCount"]


class MonthCount(ApiModel):
    month: str
    count: int


class StaffCustomerPage(ApiModel):
    items: list[StaffCustomerRow]
    total: int


class StaffSeat(ApiModel):
    licence_type: Literal["FULL", "LITE", "GUEST"]
    used: int
    limit: int | None


class StaffNoteOut(ApiModel):
    id: str
    author: str
    body: str
    at: datetime


class StaffLogRow(ApiModel):
    id: str
    at: datetime
    person: str
    action: str
    customer_id: str | None
    customer_name: str | None
    detail: str


class StaffLogPage(ApiModel):
    items: list[StaffLogRow]
    total: int


class StaffPlanChoice(ApiModel):
    code: str
    name: str


class StaffCustomer(StaffCustomerRow):
    # The plans it can be moved to.
    plans: list[StaffPlanChoice]
    cycle: Literal["monthly", "yearly"] | None
    payment_state: str
    # The plan follows a card subscription, so it is not changed by hand.
    paid_by_card: bool
    seats: list[StaffSeat]
    companies: int
    locations: int
    owner_name: str | None
    owner_email: str | None
    requests: list[HelpRequestOut]
    notes: list[StaffNoteOut]
    log: list[StaffLogRow]


class StaffNoteIn(ApiModel):
    body: Body
    request_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class StaffPlanIn(ApiModel):
    plan: str = Field(min_length=1, max_length=40)
    cycle: Literal["monthly", "yearly"]
    expires_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    full_licences: int = Field(ge=1, le=100000)
    reason: Reason


class StaffTrialIn(ApiModel):
    days: int = Field(ge=1, le=30)
    reason: Reason


class StaffPersonOut(ApiModel):
    id: str
    customer_id: str
    customer_name: str
    name: str
    email: str
    role_names: list[str]
    licence_type: Literal["FULL", "LITE", "GUEST"]
    state: Literal["active", "archived", "invited"]
    is_owner: bool
    last_active_at: datetime | None
    licence_expired: bool


class StaffPeople(ApiModel):
    items: list[StaffPersonOut]


class StaffRequestRow(ApiModel):
    id: str
    customer_id: str
    customer_name: str
    number: int
    kind: Kind
    title: str
    urgent: bool
    status: RequestStatus
    asked_by: str
    assignee_id: str | None
    assignee: str | None
    created_at: datetime
    updated_at: datetime
    answered_at: datetime | None


class StaffRequestPage(ApiModel):
    items: list[StaffRequestRow]
    total: int
    unanswered: int
    mine: int


class StaffRequestDetail(StaffRequestRow):
    page: str | None
    plan: str | None
    health: Health
    asked_by_email: str | None
    asked_by_roles: list[str]
    messages: list[HelpMessageOut]
    notes: list[StaffNoteOut]


class StaffRequestIn(ApiModel):
    """Only the fields sent are changed."""

    status: RequestStatus | None = None
    urgent: bool | None = None
    assignee_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class AnnouncementIn(ApiModel):
    kind: AnnouncementKind
    title: Title
    body: str = Field(default="", max_length=500)
    audience: Audience
    starts_at: datetime
    ends_at: datetime


class AnnouncementOut(AnnouncementIn):
    id: str
    state: Literal["showing", "scheduled", "ended"]


class AnnouncementList(ApiModel):
    items: list[AnnouncementOut]


class StaffMemberOut(ApiModel):
    user_id: str
    name: str
    email: str | None
    role: Role
    active: bool
    last_active_at: datetime | None


class StaffTeam(ApiModel):
    items: list[StaffMemberOut]


class StaffMemberIn(ApiModel):
    email: str = Field(min_length=3, max_length=254)
    role: Role


class StaffMemberChange(ApiModel):
    role: Role | None = None
    active: bool | None = None
