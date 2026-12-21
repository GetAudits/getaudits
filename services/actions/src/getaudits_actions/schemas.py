"""Request and response models of the actions service (006 T6 onward).

Field names follow the recorded configuration shape (research R2), in camelCase on the wire.
"""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from getaudits_shared.ids import normalize_id
from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class _In(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


def _id(value: str) -> str:
    return normalize_id(value)


Id = Annotated[str, AfterValidator(_id)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$"
    ),
]


def _unique(values: list[Any], what: str) -> list[Any]:
    if len(set(values)) != len(values):
        raise ValueError(f"{what} must not repeat")
    return values


class ActivityOut(_Camel):
    id: str
    at: datetime
    action: str
    entity_id: str
    user_id: str | None
    user_name: str | None = None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


# Configurations (FR-006-23).

SystemField = Literal[
    "description", "priority", "due_date", "assignees", "location", "checklist", "question"
]
SYSTEM_FIELDS: tuple[str, ...] = SystemField.__args__  # type: ignore[attr-defined]
Evidence = Literal["photo", "file", "note"]
Resolution = Literal[
    "root_cause", "resolution_summary", "corrective_action", "preventive_action", "estimated_cost"
]
Audience = Literal["raiser", "assignees", "approvers"]
# Who may reopen a closed action: people granted `reopen`, or the person who raised it.
Reopener = Literal["granted", "raiser"]


class PriorityChoice(_In):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    color: Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
    due_in_value: Annotated[int, Field(ge=1, le=1000)]
    due_in_unit: Literal["hours", "days", "weeks"]
    is_default: bool = False


class RepeatDetection(_In):
    enabled: bool = False
    window_mode: Literal["days", "audits"] = "days"
    window_days: Annotated[int, Field(ge=1, le=365)] = 30
    window_audits: Annotated[int, Field(ge=1, le=100)] = 3
    raise_priority_on_repeat: bool = False


class AssignmentRules(_In):
    allow_multiple_assignees: bool = True
    allow_independent_actions: bool = False
    create_assignees_while_raising: bool = True
    allow_creating_without_assignee: bool = False


class DuplicateRules(_In):
    mode_on_existing_action: Literal["skip", "link"] = "skip"
    allow_verification_by_reinspection: bool = False


class Settings(_In):
    """Everything a configuration decides beyond its name and scope (research R2)."""

    priority_choices: Annotated[list[PriorityChoice], Field(min_length=1, max_length=10)]
    use_priority: bool = True
    include_due_date: bool = True
    system_fields: list[SystemField] = Field(default_factory=lambda: list(SYSTEM_FIELDS))
    mandatory_fields: Annotated[list[str], Field(max_length=60)] = Field(default_factory=list)
    custom_fields: Annotated[list[Id], Field(max_length=50)] = Field(default_factory=list)
    evidence_requirements: list[Evidence] = Field(default_factory=list)
    resolution_requirements: list[Resolution] = Field(default_factory=list)
    mention_audiences: list[Audience] = Field(default_factory=lambda: ["assignees"])
    allow_reopen: bool = True
    reopen_permissions: list[Reopener] = Field(default_factory=lambda: ["granted"])
    # FR-006-10: the person who raised an action may also close or reject it.
    raisers_may_review: bool = False
    allow_extension_requests: bool = True
    # Empty: people granted `approve_extension` decide.
    extension_approvers: Annotated[list[Id], Field(max_length=50)] = Field(default_factory=list)
    allow_third_party_extensions: bool = False
    repeat_detection_rules: RepeatDetection = Field(default_factory=RepeatDetection)
    assignment_rules: AssignmentRules = Field(default_factory=AssignmentRules)
    duplicate_rules: DuplicateRules = Field(default_factory=DuplicateRules)

    @field_validator(
        "system_fields",
        "custom_fields",
        "evidence_requirements",
        "resolution_requirements",
        "mention_audiences",
        "reopen_permissions",
        "extension_approvers",
        "mandatory_fields",
    )
    @classmethod
    def _no_repeats(cls, values: list[Any]) -> list[Any]:
        return _unique(values, "Values")

    @model_validator(mode="after")
    def _consistent(self) -> "Settings":
        ids = [p.id for p in self.priority_choices]
        _unique(ids, "Priority ids")
        _unique([p.label.casefold() for p in self.priority_choices], "Priority labels")
        if sum(p.is_default for p in self.priority_choices) != 1:
            raise ValueError("Exactly one priority must be the default")
        known = set(self.system_fields) | set(self.custom_fields)
        unknown = [f for f in self.mandatory_fields if f not in known]
        if unknown:
            raise ValueError(f"Mandatory fields must be shown fields: {', '.join(unknown)}")
        if self.allow_reopen and not self.reopen_permissions:
            raise ValueError("Say who may reopen, or turn reopening off")
        if self.allow_third_party_extensions and not self.allow_extension_requests:
            raise ValueError("Third-party extensions need extension requests turned on")
        return self

    def default_priority(self) -> PriorityChoice:
        return next(p for p in self.priority_choices if p.is_default)


def default_settings() -> Settings:
    """Spec Q12: the configuration a new tenant starts with."""
    return Settings(
        priority_choices=[
            PriorityChoice(
                id="high", label="High", color="#c62828", due_in_value=1, due_in_unit="days"
            ),
            PriorityChoice(
                id="medium",
                label="Medium",
                color="#ef6c00",
                due_in_value=3,
                due_in_unit="days",
                is_default=True,
            ),
            PriorityChoice(
                id="low", label="Low", color="#2e7d32", due_in_value=7, due_in_unit="days"
            ),
        ],
        resolution_requirements=["root_cause", "resolution_summary"],
        reopen_permissions=["granted"],
        allow_extension_requests=True,
    )


Scope = Literal["all", "departments", "checklists"]


class ConfigurationIn(_In):
    name: Name
    action_type: Name
    description: Annotated[str, StringConstraints(max_length=1000)] = ""
    apply_mode: Literal["manual", "on_failure"] = "manual"
    scope: Scope = "all"
    scope_checklist_ids: Annotated[list[Id], Field(max_length=500)] = Field(default_factory=list)
    scope_department_ids: Annotated[list[Id], Field(max_length=200)] = Field(default_factory=list)
    settings: Settings

    @model_validator(mode="after")
    def _scope(self) -> "ConfigurationIn":
        _unique(self.scope_checklist_ids, "Checklists")
        _unique(self.scope_department_ids, "Departments")
        if self.scope == "all" and (self.scope_checklist_ids or self.scope_department_ids):
            raise ValueError(
                "A configuration for all checklists lists no checklists or departments"
            )
        if self.scope == "checklists" and (
            not self.scope_checklist_ids or self.scope_department_ids
        ):
            raise ValueError("Choose at least one checklist, and no departments")
        if self.scope == "departments" and (
            not self.scope_department_ids or self.scope_checklist_ids
        ):
            raise ValueError("Choose at least one department, and no checklists")
        return self


class ConfigurationChange(ConfigurationIn):
    """An edit names the version it was made from, so two editors cannot overwrite each other."""

    version: Annotated[int, Field(ge=1)]


class ConfigurationOut(_Camel):
    id: str
    name: str
    action_type: str
    description: str
    apply_mode: str
    scope: Scope
    scope_checklist_ids: list[str]
    scope_department_ids: list[str]
    is_default: bool
    version: int
    status: Literal["active", "archived"]
    settings: Settings
    priority_levels: int
    custom_field_count: int
    created_by_name: str | None
    updated_by_name: str | None
    last_used_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConfigurationVersionOut(_Camel):
    configuration_id: str
    version: int
    name: str
    settings: Settings
    created_at: datetime


# Assignee rules (FR-006-24).

RuleType = Literal["location", "checklist", "checklist_location", "ad_hoc"]


class Assignee(_In):
    """A person in GetAudits, or a third party by email (FR-006-20)."""

    user_id: Id | None = None
    email: Email | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

    @model_validator(mode="after")
    def _one(self) -> "Assignee":
        if (self.user_id is None) == (self.email is None):
            raise ValueError("An assignee is a person or an email address, not both")
        return self


class RuleIn(_In):
    name: Name
    rule_type: RuleType
    location_ids: Annotated[list[Id], Field(max_length=1000)] = Field(default_factory=list)
    checklist_ids: Annotated[list[Id], Field(max_length=500)] = Field(default_factory=list)
    assignees: Annotated[list[Assignee], Field(min_length=1, max_length=50)]

    @model_validator(mode="after")
    def _covers(self) -> "RuleIn":
        _unique(self.location_ids, "Locations")
        _unique(self.checklist_ids, "Checklists")
        _unique(
            [a.user_id or a.email for a in self.assignees],
            "Assignees",
        )
        needs_locations = self.rule_type in ("location", "checklist_location")
        needs_checklists = self.rule_type in ("checklist", "checklist_location")
        if needs_locations and not self.location_ids:
            raise ValueError("Choose at least one location")
        if needs_checklists and not self.checklist_ids:
            raise ValueError("Choose at least one checklist")
        if self.rule_type == "location" and self.checklist_ids:
            raise ValueError("A location rule lists no checklists")
        if self.rule_type == "checklist" and self.location_ids:
            raise ValueError("A checklist rule lists no locations")
        if self.rule_type == "ad_hoc" and self.checklist_ids:
            raise ValueError("An ad hoc rule lists no checklists")
        return self


class RuleOut(_Camel):
    id: str
    name: str
    rule_type: RuleType
    location_ids: list[str]
    checklist_ids: list[str]
    assignees: list[Assignee]
    is_default: bool
    status: Literal["active", "archived"]
    created_by_name: str | None
    updated_by_name: str | None
    created_at: datetime
    updated_at: datetime


# Actions (FR-006-01 to 08).

ActionStatus = Literal["open", "in_progress", "submitted", "rejected", "closed"]
QuestionId = Annotated[str, StringConstraints(min_length=1, max_length=64)]


class RaiseIn(_In):
    """Raise an action by hand: from a question of an audit, or ad hoc at a location.

    For a submitted audit the service takes the audit's details from its own copy of the
    submission; for one still in progress it takes them from here and checks them against the
    caller's access (plan A8).
    """

    source: Literal["audit", "ad_hoc"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    location_id: Id | None = None
    audit_id: Id | None = None
    question_id: QuestionId | None = None
    question_text: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None
    ) = None
    checklist_id: Id | None = None
    checklist_name: Annotated[str, StringConstraints(max_length=200)] | None = None
    version_id: Id | None = None
    department_ids: Annotated[list[Id], Field(max_length=200)] = Field(default_factory=list)
    report_no: Annotated[str, StringConstraints(pattern=r"^AUD-[0-9]{6,}$")] | None = None
    audit_date: date | None = None
    priority_id: str | None = None
    due_at: AwareDatetime | None = None
    assignees: Annotated[list[Assignee], Field(max_length=50)] | None = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _source(self) -> "RaiseIn":
        audit_fields = (self.audit_id, self.question_id, self.checklist_id, self.version_id)
        if self.source == "ad_hoc":
            if self.location_id is None:
                raise ValueError("An ad hoc action needs a location")
            if any(v is not None for v in audit_fields) or self.department_ids:
                raise ValueError("An ad hoc action names no audit, question or checklist")
            if not self.title:
                raise ValueError("An ad hoc action needs a title")
        elif self.audit_id is None or self.question_id is None:
            raise ValueError("An action from an audit names the audit and the question")
        return self


class PriorityOut(_Camel):
    id: str
    label: str
    color: str


class ActionOut(_Camel):
    id: str
    number: str
    title: str
    description: str
    source: Literal["audit", "ad_hoc", "automatic", "schedule"]
    status: ActionStatus
    overdue: bool
    archived: bool
    action_type: str
    configuration_id: str
    configuration_version: int
    priority: PriorityOut | None
    due_at: datetime | None
    time_zone: str
    company_id: str
    company_name: str
    location_id: str
    location_name: str
    checklist_id: str | None
    checklist_name: str | None
    version_id: str | None
    department_ids: list[str]
    audit_id: str | None
    report_no: str | None
    audit_date: date | None
    question_id: str | None
    question_text: str | None
    repeat_of: str | None
    duplicate_of: str | None
    raised_by: str | None
    raised_by_name: str
    raised_at: datetime
    assignees: list[Assignee]
    custom_fields: dict[str, Any]
    resolution: dict[str, Any]
    revision: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    submitted_at: datetime | None = None
    submitted_by: str | None = None
    submitted_by_name: str | None = None
    closed_at: datetime | None = None
    closed_by: str | None = None
    closed_by_name: str | None = None
    rejected_reason: str | None = None
    reopened_count: int = 0
    # 009 T4 (FR-009-04): "pending" shows as Pending approval; none when no workflow held it.
    approval_status: Literal["none", "pending", "approved", "rejected"] = "none"
    # 009 T23 (FR-009-30): the action schedule and due date that raised it.
    schedule_id: str | None = None
    scheduled_for: date | None = None


class AbilitiesOut(_Camel):
    """What the caller may do with one action now (FR-006-17), by the routes' own rules."""

    work: bool
    start: bool
    submit: bool
    review: bool
    reopen: bool
    archive: bool
    restore: bool
    request_extension: bool
    pending_extension: bool
    decide_extensions: bool
    evidence_requirements: list[Evidence]
    resolution_requirements: list[Resolution]


# Working and closing (006 T8).

LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class ResolutionIn(_In):
    """The resolution fields; empty ones are dropped (FR-006-09)."""

    root_cause: LongText | None = None
    resolution_summary: LongText | None = None
    corrective_action: LongText | None = None
    preventive_action: LongText | None = None
    estimated_cost: Annotated[float, Field(ge=0, le=1_000_000_000)] | None = None

    @field_validator(
        "root_cause", "resolution_summary", "corrective_action", "preventive_action", mode="before"
    )
    @classmethod
    def _blank_is_empty(cls, value: Any) -> Any:
        return None if isinstance(value, str) and not value.strip() else value

    def stored(self) -> dict[str, Any]:
        return self.model_dump(by_alias=False, exclude_none=True)


class ReasonIn(_In):
    reason: Reason


class NoteIn(_In):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


EvidenceKind = Literal["photo", "file", "note"]


class EvidenceIn(_In):
    """A note is kept at once; a photo or PDF file gets an upload form first."""

    kind: EvidenceKind
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None
    file_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = (
        None
    )
    content_type: Annotated[str, StringConstraints(max_length=100)] | None = None
    size: Annotated[int, Field(ge=1, le=10 * 1024 * 1024)] | None = None

    @model_validator(mode="after")
    def _complete(self) -> "EvidenceIn":
        if self.kind == "note":
            if not self.note:
                raise ValueError("Write the note")
        elif not (self.file_name and self.content_type and self.size):
            raise ValueError("A photo or file needs its name, type and size")
        return self


class EvidenceOut(_Camel):
    id: str
    kind: EvidenceKind
    note: str | None
    file_name: str | None
    content_type: str | None
    size: int | None
    state: Literal["pending", "stored", "removed"]
    added_by: str | None
    added_by_name: str
    added_at: datetime


class UploadForm(_Camel):
    """Post the file as multipart form data to `url` with these fields, the file last."""

    url: str
    fields: dict[str, str]


class EvidenceCreated(_Camel):
    evidence: EvidenceOut
    upload: UploadForm | None


class LinkOut(_Camel):
    """A short-lived link to the file (5 minutes)."""

    url: str


# Extensions (006 T9).

ExtensionStatus = Literal["pending", "approved", "rejected"]
LongReason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


class ExtensionIn(_In):
    requested_due_at: AwareDatetime
    reason: LongReason


class ApproveIn(_In):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class RejectExtensionIn(_In):
    reason: LongReason


class ExtensionOut(_Camel):
    id: str
    action_id: str
    action_number: str
    action_title: str
    location_name: str
    due_at: datetime | None
    requested_due_at: datetime
    reason: str
    status: ExtensionStatus
    requested_by: str | None
    requested_by_email: str | None
    requested_by_name: str
    decided_by: str | None
    decided_by_name: str | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime
    # The action's location zone, for showing the dates (added in 006 T14).
    time_zone: str = "UTC"
    # Set on the review list: whether the caller may approve or reject it now.
    can_decide: bool = False


class ExtensionPage(_Camel):
    """A page of requests and how many each tab holds (FR-006-13)."""

    items: list[ExtensionOut]
    total: int
    total_pages: int
    page: int
    size: int
    counts: dict[str, int]


# The actions list (006 T10).


class OverviewOut(_Camel):
    """Counts by status for the list's filters, status aside (FR-006-16)."""

    all: int
    open: int
    in_progress: int
    submitted: int
    rejected: int
    closed: int
    overdue: int


class Option(_Camel):
    id: str
    name: str


class FilterOptionsOut(_Camel):
    companies: list[Option]
    locations: list[Option]
    checklists: list[Option]
    assignees: list[Option]
    action_types: list[str]
    priorities: list[str]
    department_ids: list[str]


# Third parties (006 T11; FR-006-20 to 22; plan A12).


class CodeIn(_In):
    """Any text for the tenant: an unknown or malformed one gets the same answer."""

    tenant_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]
    email: Email


class SessionIn(CodeIn):
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


class SessionOut(_Camel):
    """Send as `Authorization: ThirdParty <token>`; it ends at `expires_at`."""

    token: str
    expires_at: datetime


class PublicActionOut(_Camel):
    """What a third party sees of their own action: no other people (FR-006-22)."""

    id: str
    number: str
    title: str
    description: str
    status: ActionStatus
    overdue: bool
    priority: PriorityOut | None
    due_at: datetime | None
    time_zone: str
    company_name: str
    location_name: str
    checklist_name: str | None
    question_text: str | None
    resolution: dict[str, Any]
    rejected_reason: str | None = None
    evidence_requirements: list[str] | None = None
    resolution_requirements: list[str] | None = None
    may_request_extension: bool | None = None


# Action schedules (009 T23; FR-009-29, FR-009-30).

Weekday = Annotated[int, Field(ge=1, le=7)]
Frequency = Literal["daily", "weekly", "monthly"]


class ActionScheduleIn(_In):
    """A schedule: what to raise, where, for whom and on which pattern (FR-009-29)."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(max_length=4000)] = ""
    configuration_id: Id
    location_id: Id
    # People in GetAudits; none routes each action by the assignee rules (FR-009-30).
    assignee_ids: Annotated[list[Id], Field(max_length=20)] = Field(default_factory=list)
    priority_id: Annotated[str, StringConstraints(max_length=64)] | None = None
    frequency: Frequency
    # ISO weekdays, 1 Monday to 7 Sunday, for weekly.
    weekdays: Annotated[list[Weekday], Field(max_length=7)] = Field(default_factory=list)
    # The day of the month for monthly; a short month uses its last day.
    month_day: Annotated[int, Field(ge=1, le=31)] | None = None
    start_date: date
    end_date: date | None = None
    # How many days before the due date the action is raised.
    lead_days: Annotated[int, Field(ge=0, le=30)] = 0

    @model_validator(mode="after")
    def _pattern(self) -> "ActionScheduleIn":
        if self.frequency == "weekly" and not self.weekdays:
            raise ValueError("Choose at least one day of the week")
        if self.frequency == "monthly" and self.month_day is None:
            raise ValueError("Choose the day of the month")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("The end date must be on or after the start date")
        self.weekdays = sorted(set(self.weekdays)) if self.frequency == "weekly" else []
        if self.frequency != "monthly":
            self.month_day = None
        self.assignee_ids = _unique(self.assignee_ids, "Assignees")
        return self


class ScheduleAssignee(_Camel):
    id: str
    name: str


class ActionScheduleOut(_Camel):
    id: str
    title: str
    description: str
    configuration_id: str
    configuration_name: str
    action_type: str
    company_id: str
    company_name: str
    location_id: str
    location_name: str
    time_zone: str
    assignees: list[ScheduleAssignee]
    priority_id: str | None
    priority_label: str | None
    frequency: Frequency
    weekdays: list[int]
    month_day: int | None
    start_date: date
    end_date: date | None
    lead_days: int
    #: The pattern in words, for example "Weekly on Mon, Thu".
    pattern: str
    #: The next due date at the location, from today; none once the schedule has ended.
    next_due: date | None
    status: Literal["active", "archived"]
    raised_count: int
    last_raised_for: date | None
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class ScheduleOccurrence(_Camel):
    """One due date of a schedule, raised or still to come (the calendar, FR-009-29)."""

    schedule_id: str
    title: str
    location_name: str
    due_date: date
    action_id: str | None = None
    action_number: str | None = None
    action_status: str | None = None
    #: Why no action was raised for a past due date, when none was.
    skipped: str | None = None


class ScheduleCalendarOut(_Camel):
    from_date: date
    to_date: date
    items: list[ScheduleOccurrence]


class SchedulePriority(_Camel):
    id: str
    label: str
    is_default: bool


class ScheduleConfigurationOut(_Camel):
    """An active action configuration a schedule may raise with, and its priorities (FR-009-29)."""

    id: str
    name: str
    action_type: str
    priorities: list[SchedulePriority]


class ScheduleSummaryOut(_Camel):
    """Counts for the summary view (FR-009-29)."""

    active: int
    archived: int
    daily: int
    weekly: int
    monthly: int
    due_next_7_days: int
    raised_last_30_days: int
    open_from_schedules: int
    overdue_from_schedules: int
