"""What Copilot leaves out of a model request (feature 010 T7; FR-010-03; AC-010-05).

Emails and phone numbers are replaced with a placeholder before anything is sent. Names of
people the person can see in analytics (auditors, assignees, people seen) and the person's own
name become "Person 1", "Person 2" and so on within one answer; the mapping stays in the request
and the real names are put back in the answer before it is shown or stored. A name the service
does not know (typed by hand and not in the tenant's data) cannot be told apart from other words
and is sent as typed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
# Seven or more digits, with spaces, dots, dashes or brackets between, an optional leading +.
PHONE = re.compile(r"(?<![\w.])\+?\(?\d(?:[\s().-]*\d){6,}(?![\w])")
EMAIL_MARK = "[email removed]"
PHONE_MARK = "[phone removed]"
# Dates and times are not phone numbers.
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{1,2}[./-]\d{1,2}[./-]\d{2,4}$")


def _phone(match: re.Match[str]) -> str:
    text = match.group(0)
    return text if _DATE.match(text.strip()) else PHONE_MARK


def _is_id(key: str) -> bool:
    return key in ("id", "ids") or key.endswith(("Id", "Ids", "_id", "_ids"))


class Redactor:
    """One answer's replacements: contact details out, people's names to "Person N" and back."""

    def __init__(self, names: Iterable[str]) -> None:
        # Longest first, so a full name wins over a shorter one inside it; then by name, so the
        # numbering does not depend on the order the names came in.
        unique = sorted(
            {n.strip() for n in names if n and len(n.strip()) >= 3}, key=lambda n: (-len(n), n)
        )
        self.labels = {name: f"Person {i}" for i, name in enumerate(unique, start=1)}
        self._names = (
            re.compile(
                r"(?<!\w)(" + "|".join(re.escape(n) for n in unique) + r")(?!\w)", re.IGNORECASE
            )
            if unique
            else None
        )
        self._by_lower = {n.lower(): label for n, label in self.labels.items()}
        self._back = {label: name for name, label in self.labels.items()}

    def text(self, value: str) -> str:
        value = EMAIL.sub(EMAIL_MARK, value)
        value = PHONE.sub(_phone, value)
        if self._names is not None:
            value = self._names.sub(lambda m: self._by_lower[m.group(0).lower()], value)
        return value

    def value(self, value: Any) -> Any:
        """Every string in a JSON value, redacted."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.value(v) for v in value]
        if isinstance(value, dict):
            # Ids (`id`, `locationId`, `checklistIds`, ...) are kept as they are.
            return {k: v if _is_id(k) else self.value(v) for k, v in value.items()}
        return value

    def restore(self, value: str) -> str:
        """The answer with real names back in, for the page only."""
        if not self._back:
            return value
        pattern = re.compile(
            r"\b(" + "|".join(re.escape(label) for label in self._back) + r")\b(?!\d)"
        )
        return pattern.sub(lambda m: self._back[m.group(0)], value)
