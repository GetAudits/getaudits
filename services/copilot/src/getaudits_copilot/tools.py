"""Copilot's read tools (feature 010 T7; FR-010-11, 14; AC-010-04; plan A6; research R10).

Each tool is a strict tool the model may call; its handler asks the analytics internal function
with the person's own access grant, so a figure Copilot uses is one the person could see on the
page. Nothing here writes: Copilot cannot create, change or delete anything.

Each answer that used figures ends with them: a label and a link to the analytics page with the
same filters (the pages read the same query parameters).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from getaudits_shared.internal import InternalCallError, InternalRefusal

from getaudits_copilot.privacy import Redactor

MAX_RESULT_CHARS = 30_000
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID = re.compile(r"^[0-9a-f]{32}$")


def _ids(description: str) -> dict[str, Any]:
    return {"type": "array", "items": {"type": "string"}, "description": description}


_FILTERS: dict[str, Any] = {
    "from": {
        "type": ["string", "null"],
        "description": "First audit date, YYYY-MM-DD; null for the last 30 days.",
    },
    "to": {
        "type": ["string", "null"],
        "description": "Last audit date, YYYY-MM-DD; null for today.",
    },
    "companyIds": _ids("Company ids from list_checklists; empty for every company."),
    "locationIds": _ids("Location ids from list_checklists; empty for every location."),
    "checklistIds": _ids("Checklist ids from list_checklists; empty for every checklist."),
}


def _tool(name: str, description: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    properties = {**(extra or {}), **_FILTERS}
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


TOOLS: list[dict[str, Any]] = [
    _tool(
        "audit_results",
        "Submitted audits grouped by company, location or checklist for a period: completed,"
        " average, lowest and highest score, failed answers and score bands, with a total.",
        {"groupBy": {"type": "string", "enum": ["company", "location", "checklist"]}},
    ),
    _tool(
        "failed_questions",
        "The questions failed most often for a period: answered, failed, failure rate and"
        " average score, highest failure rate first.",
        {"limit": {"type": "integer", "description": "How many questions, 1 to 25."}},
    ),
    _tool(
        "actions_summary",
        "Corrective actions for a period: raised and closed per week, open and overdue by"
        " priority, average days to close, repeats and the locations with most open actions.",
    ),
    _tool(
        "schedule_completion",
        "Scheduled audits for a period: planned, completed on time, late, missed and skipped,"
        " overall, by location and by checklist.",
    ),
    {
        "name": "list_checklists",
        "description": "The companies, locations and checklists the person can see, with the ids"
        " the other tools filter by.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
]
NAMES = {t["name"] for t in TOOLS}

# FR-010-13: offered only to people who may create checklists. It makes a draft the person sees
# as a card; nothing is saved until they press Use this draft.
DRAFT_TOOL: dict[str, Any] = {
    "name": "draft_checklist",
    "description": "Draft a new checklist for the person to check and open. Use it only when the"
    " person asks for a checklist, template or inspection form. The draft is shown to them as a"
    " card; it is not saved.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "request": {
                "type": "string",
                "description": "What the checklist is for, in the person's words, with any"
                " industry, scoring and number of questions they gave.",
            }
        },
        "required": ["request"],
        "additionalProperties": False,
    },
}

# Where each tool's figures are on the analytics pages (the remote's routes).
PAGES = {
    "audit_results": "/analytics/summary",
    "failed_questions": "/analytics/dashboard",
    "actions_summary": "/analytics/insights/actions",
    "schedule_completion": "/analytics/insights/schedules",
}
LABELS = {
    "audit_results": "Audit results by {group}",
    "failed_questions": "Most failed questions",
    "actions_summary": "Actions",
    "schedule_completion": "Schedule completion",
}


@dataclass(frozen=True)
class ToolResult:
    content: str
    is_error: bool
    figure: dict[str, Any] | None


MAX_IDS = 50


class TooManyIdsError(ValueError):
    pass


def query_of(args: dict[str, Any]) -> dict[str, list[str]]:
    """The tool's filters as analytics page query parameters (also the figure link's). More than
    MAX_IDS ids in one filter raises TooManyIdsError rather than reading figures for only some
    of them (CodeAnt on #432)."""
    query: dict[str, list[str]] = {}
    for key in ("from", "to"):
        value = args.get(key)
        if isinstance(value, str) and _DATE.match(value):
            query[key] = [value]
    for key, name in (
        ("companyIds", "company"),
        ("locationIds", "location"),
        ("checklistIds", "checklist"),
    ):
        values = [v for v in args.get(key) or [] if isinstance(v, str) and _ID.match(v)]
        if len(values) > MAX_IDS:
            raise TooManyIdsError(key)
        if values:
            query[name] = values
    return query


def _figure(name: str, args: dict[str, Any], query: dict[str, list[str]]) -> dict[str, Any]:
    params = dict(query)
    group = args.get("groupBy") or "location"
    if name == "audit_results":
        params = {"groupBy": [group], **params}
    period = ""
    if "from" in query or "to" in query:
        period = f", {query.get('from', ['the start'])[0]} to {query.get('to', ['today'])[0]}"
    return {
        "tool": name,
        "label": LABELS[name].format(group=group) + period,
        "link": PAGES[name] + ("?" + urlencode(params, doseq=True) if params else ""),
    }


async def run_tool(
    analytics: Any, tenant_id: str, grant: str, name: str, args: Any, redactor: Redactor
) -> ToolResult:
    """Run one tool call. Failures come back to the model as errors, so it can say the figures
    are not available instead of guessing (plan A7)."""
    if name not in NAMES or not isinstance(args, dict):
        return ToolResult(f"There is no tool {name!r}.", True, None)
    if analytics is None:
        return ToolResult("The figures are not available right now.", True, None)
    try:
        query = query_of(args)
    except TooManyIdsError as exc:
        return ToolResult(
            f"{exc} may hold at most {MAX_IDS} ids. Leave it empty for all, or ask for fewer.",
            True,
            None,
        )
    extra: dict[str, Any] = {}
    if name == "audit_results":
        extra["groupBy"] = args.get("groupBy") or "location"
    if name == "failed_questions":
        limit = args.get("limit")
        extra["limit"] = limit if isinstance(limit, int) and 1 <= limit <= 25 else 10
    try:
        if name == "list_checklists":
            result = await analytics.call(name, tenant_id, grant=grant)
        else:
            result = await analytics.call(name, tenant_id, grant=grant, query=query, **extra)
    except InternalRefusal as refusal:
        if refusal.code == "forbidden":
            return ToolResult("The person does not have access to these figures.", True, None)
        return ToolResult(f"The figures could not be read: {refusal.message}", True, None)
    except InternalCallError:
        return ToolResult("The figures are not available right now.", True, None)
    content = json.dumps(redactor.value(result), separators=(",", ":"))
    if len(content) > MAX_RESULT_CHARS:
        content = content[:MAX_RESULT_CHARS] + " [cut: ask for fewer rows or a narrower filter]"
    figure = _figure(name, extra, query) if name in PAGES else None
    return ToolResult(content, False, figure)
