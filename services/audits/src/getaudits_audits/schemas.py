"""Request and response models for the audits API (005 T7; FR-005-01 to 16; plan A8, A9)."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Note = Annotated[str, StringConstraints(max_length=2000)]
MAX_SETUP_FIELDS = 50
MAX_CHANGES = 200


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class _Strict(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class Position(_Strict):
    """Where the device was, as it reported it (009 T15; FR-009-19)."""

    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    accuracy_meters: Annotated[float, Field(gt=0, le=100_000)]
    captured_at: datetime | None = None


class Location(_Strict):
    """A copy of the location as the start screen chose it (plan A8)."""

    id: Id
    code: Annotated[str, StringConstraints(max_length=100)] = ""
    name: Name
    time_zone: Annotated[str, StringConstraints(min_length=1, max_length=64)]


class SetupAnswer(_Strict):
    """One setup field answered on the start screen, with copies of its name and type."""

    field_id: Id
    field_name: Name
    field_type: Literal["text", "number", "email", "single_choice", "multi_choice"]
    value: (
        Annotated[str, StringConstraints(max_length=2000)]
        | float
        | Annotated[list[Annotated[str, StringConstraints(max_length=200)]], Field(max_length=100)]
        | None
    ) = None


class StartIn(_Strict):
    company_id: Id
    company_name: Name
    location: Location
    checklist_id: Id
    audit_date: date | None = None
    auditor_id: Id | None = None
    # 009 T15: required when governance requires location at start.
    position: Position | None = None
    auditor_name: Name | None = None
    setup: Annotated[list[SetupAnswer], Field(max_length=MAX_SETUP_FIELDS)] = Field(
        default_factory=list
    )
    occurrence_id: Id | None = None


class AnswerChange(_Strict):
    """Set (`value`), clear (`clear`) or annotate (`note`) one answer (plan A9)."""

    question_id: Id
    value: Any = None
    clear: bool = False
    note: Note | None = None


class AnswersIn(_Strict):
    base_revision: Annotated[int, Field(ge=0)]
    changes: Annotated[list[AnswerChange], Field(min_length=1, max_length=MAX_CHANGES)]


class ScoreOut(_Camel):
    revision: int
    score: float
    max_score: float
    percentage: float | None
    failed_count: int


class Answer(_Camel):
    value: Any = None
    note: str | None = None
    answered_at: datetime | None = None
    answered_by: str | None = None


class StartableChecklist(_Camel):
    id: str
    name: str
    department_ids: list[str]
    tag_ids: list[str]
    version_id: str
    version_number: int


AttachmentKind = Literal["photo", "file"]


class AttachmentOut(_Camel):
    """A photo or document on one question (FR-005-12)."""

    id: str
    question_id: str
    kind: AttachmentKind
    file_name: str
    content_type: str
    size: int
    state: Literal["pending", "stored", "removed"]
    added_at: datetime
    has_original: bool = Field(
        default=False, description="A stamped photo whose original is kept (009 T15)"
    )


class OriginalIn(_Strict):
    """The unstamped photo, kept for the record when the browser stamps a photo (009 T15)."""

    content_type: str = Field(min_length=1, max_length=100)
    size: int = Field(ge=1, le=10 * 1024 * 1024)


class AttachmentIn(_Strict):
    question_id: str = Field(min_length=1, max_length=64)
    kind: AttachmentKind
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    size: int = Field(ge=1, le=10 * 1024 * 1024)
    original: OriginalIn | None = None


class UploadForm(_Camel):
    """Post the file as multipart form data to `url` with these fields, the file last."""

    url: str
    fields: dict[str, str]


class AttachmentCreated(_Camel):
    attachment: AttachmentOut
    upload: UploadForm
    original_upload: UploadForm | None = Field(
        default=None, description="Post the original photo here when one was declared"
    )


class LinkOut(_Camel):
    """A short-lived link to the file (5 minutes)."""

    url: str


ApprovalStatus = Literal["none", "pending", "approved", "rejected"]


class AuditOut(_Camel):
    id: str
    report_no: str
    status: Literal["in_progress", "submitted"]
    archived: bool
    archive_reason: str | None = None
    company_id: str
    company_name: str
    location: Location
    checklist_id: str
    checklist_name: str
    department_ids: list[str]
    version_id: str
    version_number: int
    occurrence_id: str | None = None
    auditor_id: str
    auditor_name: str
    audit_date: date
    revision: int
    score: float
    max_score: float
    percentage: float | None
    rating: Literal["good", "needs_improvement", "poor", "not_scored"]
    failed_count: int
    setup: list[SetupAnswer]
    answers: dict[str, Answer]
    started_at: datetime
    submitted_at: datetime | None = None
    submitted_by_name: str | None = None
    reopened_count: int
    updated_at: datetime
    # 009 T4 (FR-009-04): "pending" shows as Pending approval; none when no workflow held it.
    approval_status: ApprovalStatus = "none"
    # 009 T15 (FR-009-19): where the audit was started and submitted, when captured.
    start_position: Position | None = None
    submit_position: Position | None = None
    content: dict[str, Any]
    attachments: list[AttachmentOut] = []


Rating = Literal["good", "needs_improvement", "poor", "not_scored"]
Status = Literal["in_progress", "submitted"]


class AuditRow(_Camel):
    """One row of the audits list (FR-005-22)."""

    id: str
    report_no: str
    company_id: str
    company_name: str
    checklist_id: str
    checklist_name: str
    version_number: int
    department_ids: list[str]
    location_id: str
    location_name: str
    time_zone: str
    audit_date: date
    updated_at: datetime
    auditor_id: str
    auditor_name: str
    status: Status
    archived: bool
    score: float
    max_score: float
    percentage: float | None
    rating: Rating
    failed_count: int
    approval_status: ApprovalStatus = "none"


class AuditPage(_Camel):
    items: list[AuditRow]
    total: int
    page: int
    size: int


class ReasonIn(_Strict):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class SubmitIn(_Camel):
    """009 T15: the position at completion, required when governance requires it. Other
    fields are ignored, as before T15, when the submit had no body."""

    position: Position | None = None


class ArchiveIn(_Strict):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class ActivityOut(_Camel):
    id: str
    at: datetime
    action: str
    user_id: str | None = None
    user_name: str | None = None
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None


class ActivityPage(_Camel):
    items: list[ActivityOut]
    total: int
    page: int
    size: int


class Named(_Camel):
    id: str
    name: str


class ChecklistChoice(Named):
    versions: list[int]


class FilterOptionsOut(_Camel):
    """Choices for the audits list filters, from the audits the caller can see (FR-005-23)."""

    companies: list[Named]
    checklists: list[ChecklistChoice]
    locations: list[Named]
    auditors: list[Named]
    department_ids: list[str]
