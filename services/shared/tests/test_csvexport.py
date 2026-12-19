"""CSV export helper (006 T1; plan A23; AC-006-11)."""

import csv
import io

import pytest
from getaudits_shared.csvexport import MAX_ROWS, TooManyRows, csv_text, safe_cell

COLUMNS = [("name", "Name"), ("score", "Score"), ("tags", "Tags")]


def test_starts_with_a_bom_then_the_chosen_headers():
    text = "".join(csv_text(COLUMNS, [{"name": "Site A", "score": 66.7, "tags": ["x", "y"]}]))
    assert text.startswith("\ufeffName,Score,Tags\r\n")
    rows = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"))))
    assert rows[1] == ["Site A", "66.7", "x; y"]


def test_missing_and_empty_values_are_blank():
    text = "".join(csv_text(COLUMNS, [{"name": None}]))
    assert text.splitlines()[1] == ",,"


@pytest.mark.parametrize("value", ["=1+1", "+cmd", "-2+3", "@SUM(A1)", "\tx", "\rx"])
def test_formula_like_text_is_neutralised(value):
    assert safe_cell(value) == "'" + value


def test_numbers_and_plain_text_are_kept():
    assert safe_cell(-5) == "-5"
    assert safe_cell(3.5) == "3.5"
    assert safe_cell(True) == "Yes"
    assert safe_cell("Kitchen, back") == "Kitchen, back"


def test_quotes_and_commas_survive_a_round_trip():
    text = "".join(csv_text([("n", "N")], [{"n": 'He said "no", twice'}]))
    assert list(csv.reader(io.StringIO(text.removeprefix("\ufeff"))))[1] == ['He said "no", twice']


def test_more_than_the_limit_is_refused():
    rows = ({"name": str(i)} for i in range(MAX_ROWS + 1))
    with pytest.raises(TooManyRows):
        "".join(csv_text(COLUMNS, rows))
    assert MAX_ROWS == 10_000
