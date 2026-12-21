"""Events between services (005 plan A1; ADR-002 rule 2).

A service never calls another while changing data. It writes an event to its own outbox in the
same transaction (`outbox.enqueue`); the relay publishes it (`relay`); each consuming service
applies it once (`consumer`). `ROUTES` is the one list of which service consumes which kind; the
SNS subscription filter policies and the local relay are both built from it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]

ROUTES: dict[str, tuple[str, ...]] = {
    # forms: a checklist's current state and published version; audits keeps a copy
    # (005 FR-005-30; sent on publish, unpublish, edit, archive and restore).
    "checklist.changed": ("audits",),
    # audits: an audit linked to an occurrence moved (004 FR-004-18, 005 FR-005-28).
    # analytics (007 T8): keeps fact copies of audits and actions for dashboards.
    "audit.started": ("schedules", "analytics"),
    # actions (006 T7): raise on failure, keep a copy, note reopen and archive on actions.
    # reports (006 T18): keep a copy for reports and summaries; withdraw it on reopen.
    # notifications (006 T24): custom notifications on score and failed answers.
    # workflows (009 T6): a matching workflow starts an approval; reopen and archive cancel it.
    "audit.submitted": (
        "schedules",
        "actions",
        "reports",
        "notifications",
        "analytics",
        "workflows",
    ),
    "audit.reopened": ("schedules", "actions", "reports", "analytics", "workflows"),
    # schedules: the occurrence refused the link; the audit carries on unlinked (005 FR-005-29).
    "occurrence.link_refused": ("audits",),
    # 006 (plan A2). Each kind is known now so producers can send it; its consumers (actions,
    # reports, notifications) join here when their consumer apps exist, so the local relay never
    # posts to a service that is not running yet. A kind with no consumer is published and dropped.
    "audit.archived": ("actions", "reports", "analytics", "workflows"),
    # notifications (006 T24): schedule missed, skipped and completed for the assignees.
    "occurrence.changed": ("notifications",),
    # workflows (009 T6): an action submitted for review starts an approval; leaving review ends it.
    "action.changed": ("reports", "notifications", "analytics", "workflows"),
    # notifications (006 T24): distribution rules send the report.
    "report.ready": ("notifications",),
    # reports makes its current PDFs again when report settings change (006 T21).
    "report.settings_changed": ("reports",),
    # 009 (plan A2). Approvals, from workflows (009 T4): audits and actions hold the record and
    # apply the outcome, notifications tells approvers and submitters, analytics keeps pending
    # audits out of scores.
    "approval.started": ("audits", "actions", "notifications", "analytics"),
    "approval.decided": ("audits", "actions", "notifications", "analytics"),
    # Evidence files: audits and actions to the media gallery (group 2); the media consumer keeps
    # the gallery index (009 T10).
    "media.added": ("media",),
    "media.removed": ("media",),
    # A media report to make (009 T9): the media service queues it and its consumer builds it.
    "media.report_requested": ("media",),
    # 010 T3 (FR-010-04, plan A9): 80 percent of a tenant's monthly AI allowance is used; the
    # administrator who turned AI on is told once that month.
    "ai.allowance_warning": ("notifications",),
    # 010 T9 (FR-010-02): AI turned on or off for a tenant; platform keeps the switch so `/me`
    # leaves the Copilot menu item and the AI entry points out while AI is off.
    "ai.setting_changed": ("platform",),
    # Every service's activity log entry, to the platform's audit trail (group 4).
    "activity.recorded": ("platform",),
}
SERVICES: tuple[str, ...] = tuple(sorted({s for targets in ROUTES.values() for s in targets}))


class Event(BaseModel):
    """The envelope every event travels in; `data` is the kind's own payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: Hex
    kind: str
    tenant_id: Hex
    at: datetime
    producer: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]{0,30}$")]
    data: dict[str, Any] = Field(default_factory=dict)

    @field_validator("kind")
    @classmethod
    def _known_kind(cls, value: str) -> str:
        if value not in ROUTES:
            raise ValueError(f"unknown event kind {value!r}")
        return value

    @field_validator("at")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("event times carry a time zone")
        return value


def consumers_of(kind: str) -> tuple[str, ...]:
    return ROUTES.get(kind, ())


def kinds_for(service: str) -> list[str]:
    """The kinds a service consumes, in name order."""
    return sorted(kind for kind, targets in ROUTES.items() if service in targets)


def filter_policy(service: str) -> dict[str, list[str]]:
    """SNS subscription filter policy on the `kind` message attribute for one consumer."""
    return {"kind": kinds_for(service)}
