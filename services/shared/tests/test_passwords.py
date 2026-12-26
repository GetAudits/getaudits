"""033 T1: one list of password rules, for the page and the server (FR-033-16; AC-033-15)."""

import pytest
from getaudits_shared.passwords import RULES, broken_rules, broken_text


@pytest.mark.parametrize(
    ("password", "broken"),
    [
        ("Harbour-lamp-42", []),
        ("Aa1!aaaa", []),
        ("Aa1!aaa", ["length"]),
        ("HARBOUR-42", ["lower"]),
        ("harbour-42", ["upper"]),
        ("Harbour-lamp", ["number"]),
        ("Harbour42", ["symbol"]),
        ("Harbour 42", ["symbol"]),
        ("", ["length", "lower", "upper", "number", "symbol"]),
        ("Aa1!" * 65, ["length"]),
    ],
)
def test_names_each_rule_that_is_broken(password, broken):
    assert broken_rules(password) == broken


def test_the_sentence_names_the_rules_and_not_the_password():
    assert broken_text("Harbour-lamp-42") == ""
    said = broken_text("harbour")
    assert "a capital letter" in said and "a number" in said
    assert "harbour" not in said


def test_every_rule_has_words_for_the_page():
    assert [code for code, _ in RULES] == ["length", "lower", "upper", "number", "symbol"]
    assert all(text for _, text in RULES)
