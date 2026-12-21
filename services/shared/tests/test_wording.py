"""Wording rules shared by the template library and AI output (010 T4; articles 8 and 9)."""

from getaudits_shared.wording import texts, wording_problems


def test_claim_words_em_dash_and_other_products_are_found():
    found = wording_problems(
        ["This site is compliant", "Walk round \u2014 quickly", "Like g" + "oaudits does", "Fine"]
    )
    assert [code for code, _ in found] == ["claim_word", "em_dash", "other_product"]
    for word in (
        "certified",
        "Accreditation",
        "guaranteed",
        "compliance",
        # CodeAnt on #429: every form of the words.
        "guaranteeing",
        "comply",
        "complies",
        "certifying",
        "accrediting",
    ):
        assert wording_problems([word]), word
    assert wording_problems(["A guard rail", "certain", "complete", "complement", "compiled"]) == []


def test_texts_walks_nested_values():
    value = {"a": ["one", {"b": "two"}], "c": 3, "d": ("three",)}
    assert list(texts(value)) == ["one", "two", "three"]
