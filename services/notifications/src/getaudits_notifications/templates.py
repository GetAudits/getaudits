"""Email templates: placeholders, the two defaults and rendering (006 FR-006-32; BR-006-06).

A template is a subject and a body with placeholders written `{{name}}`. Rendering fills each
placeholder with its value: the plain-text part keeps the values as they are (with line breaks
removed from the subject, so a value can never add a mail header); the HTML part escapes the
template text and every value, so a location or auditor name can never add markup. A template
may use only the known placeholders; any other `{{...}}` is refused when it is saved.

The texts describe what happened in an audit. They never claim compliance or certification
(constitution; BR-006-06).
"""

import html
import re
from collections.abc import Mapping
from dataclasses import dataclass

# FR-006-32, in the order the editor lists them.
PLACEHOLDERS: dict[str, str] = {
    "audit_date": "Audit date",
    "location_code": "Location code",
    "location": "Location",
    "checklist": "Checklist",
    "score": "Score",
    "rating": "Rating",
    "auditor": "Auditor",
    "report_no": "Report number",
    "report_link": "Report link",
    "status": "Status",
}
_TOKEN = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
_ANY = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
_LINE_BREAKS = re.compile(r"[\r\n]+")


@dataclass(frozen=True)
class Default:
    key: str
    name: str
    subject: str
    body: str


DEFAULTS: tuple[Default, ...] = (
    Default(
        key="completion",
        name="Completion notice",
        subject="Audit {{report_no}} completed at {{location}}",
        body=(
            "Hello,\n\n"
            "The {{checklist}} audit at {{location}} ({{location_code}}) on {{audit_date}} "
            "was submitted by {{auditor}}.\n\n"
            "Score: {{score}} ({{rating}})\n"
            "Status: {{status}}\n\n"
            "Open the report: {{report_link}}\n"
            "The link works for 7 days."
        ),
    ),
    Default(
        key="critical",
        name="Critical findings alert",
        subject="Findings to review in audit {{report_no}} at {{location}}",
        body=(
            "Hello,\n\n"
            "The {{checklist}} audit at {{location}} ({{location_code}}) on {{audit_date}} "
            "has findings to review.\n\n"
            "Score: {{score}} ({{rating}})\n"
            "Auditor: {{auditor}}\n\n"
            "Open the report: {{report_link}}\n"
            "The link works for 7 days."
        ),
    ),
)

# Invented values for the preview: no real person, place or audit.
SAMPLE: dict[str, str] = {
    "audit_date": "2027-01-06",
    "location_code": "S-001",
    "location": "Sample site",
    "checklist": "Sample checklist",
    "score": "82.5%",
    "rating": "Good",
    "auditor": "Sam Sample",
    "report_no": "AUD-000001",
    "report_link": "https://example.invalid/report",
    "status": "Submitted",
}


def unknown_placeholders(*texts: str) -> list[str]:
    """Every `{{...}}` in the texts that is not a known placeholder, in order, once each."""
    out: list[str] = []
    for text in texts:
        for match in _ANY.finditer(text):
            name = match.group(1).strip()
            if name not in PLACEHOLDERS and name not in out:
                out.append(name)
    return out


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str


def _fill(template: str, values: Mapping[str, str], escape) -> str:
    parts: list[str] = []
    last = 0
    for match in _TOKEN.finditer(template):
        parts.append(escape(template[last : match.start()], None))
        parts.append(escape(values.get(match.group(1), ""), match.group(1)))
        last = match.end()
    parts.append(escape(template[last:], None))
    return "".join(parts)


def _plain(text: str, _key: str | None) -> str:
    return text


def _html(text: str, key: str | None) -> str:
    if key == "report_link" and text.startswith("https://"):
        link = html.escape(text, quote=True)
        return f'<a href="{link}">{link}</a>'
    return html.escape(text, quote=True).replace("\n", "<br>\n")


def render(subject: str, body: str, values: Mapping[str, str]) -> Rendered:
    """Fill the placeholders; values missing from `values` become empty."""
    filled_subject = _LINE_BREAKS.sub(" ", _fill(subject, values, _plain)).strip()
    return Rendered(
        subject=filled_subject,
        text=_fill(body, values, _plain),
        html=f"<!DOCTYPE html><html><body><p>{_fill(body, values, _html)}</p></body></html>",
    )
