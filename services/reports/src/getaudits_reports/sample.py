"""A made-up audit for the report settings preview (006 T21; FR-006-27).

Every name, id and value here is invented for the preview; none comes from a real tenant.
"""

from datetime import UTC, date, datetime
from typing import Any

from getaudits_reports.model import (
    ActionOut,
    HistoryPoint,
    ReportModel,
    ReportSettings,
    build_report,
)

AUDIT_ID = "5a" * 16
CHECKLIST_ID = "5b" * 16
LOCATION_ID = "5c" * 16
SUBMITTED_AT = datetime(2027, 1, 6, 9, 30, tzinfo=UTC)


def _id(n: int) -> str:
    return f"{n:032x}"


def _yes_no(qid: int, text: str) -> dict[str, Any]:
    return {
        "id": _id(qid),
        "type": "single-choice",
        "text": text,
        "options": [
            {"id": _id(qid * 10 + 1), "label": "Yes", "score": 1},
            {"id": _id(qid * 10 + 2), "label": "No", "score": 0, "failed": True},
            {"id": _id(qid * 10 + 3), "label": "N/A", "na": True},
        ],
    }


CONTENT: dict[str, Any] = {
    "scoring": True,
    "pages": [
        {
            "id": _id(1),
            "title": "Sample page",
            "sections": [
                {
                    "id": _id(2),
                    "title": "Entrance",
                    "questions": [
                        _yes_no(10, "Is the entrance clear?"),
                        _yes_no(11, "Are the signs in place?"),
                    ],
                },
                {
                    "id": _id(3),
                    "title": "Storage",
                    "questions": [
                        _yes_no(12, "Are shelves labelled?"),
                        {"id": _id(13), "type": "number", "text": "Room temperature", "unit": "C"},
                    ],
                },
            ],
        }
    ],
}

READ: dict[str, Any] = {
    "audit": {
        "id": AUDIT_ID,
        "reportNo": "AUD-000001",
        "companyName": "Sample company",
        "location": {
            "id": LOCATION_ID,
            "code": "SAMPLE-1",
            "name": "Sample site",
            "timeZone": "UTC",
        },
        "checklistName": "Sample checklist",
        "versionNumber": 1,
        "auditorName": "Sample auditor",
        "auditDate": "2027-01-06",
        "score": 2,
        "maxScore": 3,
        "percentage": 66.7,
        "rating": "poor",
        "failedCount": 1,
        "setup": [{"fieldName": "Shift", "fieldType": "single_choice", "value": "Day"}],
        "answers": {
            _id(10): {"value": [_id(101)]},
            _id(11): {"value": [_id(112)], "note": "One sign is missing"},
            _id(12): {"value": [_id(121)]},
            _id(13): {"value": 18},
        },
        "submittedAt": SUBMITTED_AT.isoformat(),
        "submittedByName": "Sample auditor",
    },
    "content": CONTENT,
    "attachments": [],
}

PLACE: dict[str, Any] = {
    "address": {
        "street": "1 Sample Street",
        "city": "Sample City",
        "state": None,
        "postcode": "00000",
        "country": None,
    }
}

HISTORY = [
    HistoryPoint(
        audit_id=_id(900 + i),
        report_no=f"AUD-00000{i}",
        audit_date=date(2026, 10 + i, 6) if i < 3 else date(2027, 1, 6),
        percentage=pct,
        rating=rating,
        current=i == 3,
    )
    for i, (pct, rating) in enumerate(
        [(80.0, "needs_improvement"), (90.0, "good"), (75.0, "needs_improvement"), (66.7, "poor")]
    )
]

ACTIONS = [
    ActionOut(
        action_id=_id(950),
        number="ACT-000001",
        title="Replace the missing sign",
        status="open",
        priority="high",
        due_at=datetime(2027, 1, 13, 17, 0, tzinfo=UTC),
        question_id=_id(11),
        assignees=["Sample manager"],
    )
]


async def preview(settings: ReportSettings, version: int) -> ReportModel:
    """The sample audit's report as the given settings would show it."""
    copy = {"checklist_id": CHECKLIST_ID, "location_id": LOCATION_ID}
    return await build_report(
        None,  # type: ignore[arg-type]  (nothing is read from the database)
        copy,
        READ,
        PLACE,
        settings=(version, settings),
        history=HISTORY,
        actions=ACTIONS,
    )
