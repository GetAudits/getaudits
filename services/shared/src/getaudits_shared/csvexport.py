"""CSV exports of list screens (006 plan A23; FR-006-29; AC-006-11).

UTF-8 with a byte order mark so spreadsheet apps read accents correctly, the columns the user
chose with their screen headers, and at most `MAX_ROWS` rows: a route queries `MAX_ROWS + 1`
rows and answers 422 `too_many_rows` when `TooManyRows` is raised, before anything is sent.

Text that a spreadsheet would read as a formula (starting with =, +, -, @, tab or carriage
return) gets a leading apostrophe, so an exported answer can never run as a formula.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any

MAX_ROWS = 10_000
BOM = "\ufeff"
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class TooManyRows(Exception):  # noqa: N818  (named for the 422 code it becomes)
    """More rows than an export may hold; narrow the filters."""

    def __init__(self, limit: int = MAX_ROWS) -> None:
        super().__init__(f"An export holds at most {limit} rows. Narrow the filters.")
        self.limit = limit


def safe_cell(value: Any) -> str:
    """One cell as text: blank for None, Yes or No for booleans, lists joined with '; '."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, list | tuple):
        value = "; ".join(safe_cell(v) for v in value)
    text = str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def _line(cells: Sequence[str]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer).writerow(cells)
    return buffer.getvalue()


def csv_text(
    columns: Sequence[tuple[str, str]],
    rows: Iterable[Mapping[str, Any]],
    *,
    limit: int = MAX_ROWS,
) -> Iterator[str]:
    """Yield the export a line at a time: BOM and headers, then one line per row."""
    yield BOM + _line([header for _, header in columns])
    for count, row in enumerate(rows, start=1):
        if count > limit:
            raise TooManyRows(limit)
        yield _line([safe_cell(row.get(key)) for key, _ in columns])
