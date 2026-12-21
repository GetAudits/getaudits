"""Wording rules for text the product writes for people (constitution articles 8 and 9).

Moved from the forms library check (008 plan A10) in 010 T4, so library templates and AI drafts
and answers are held to the same rules: no claim of compliance, certification, accreditation or
a guarantee; no em dash; no other product's name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

# Every form of the words (CodeAnt on #429: "guaranteeing" and "comply" were missed): comply,
# compliant, compliance; certify, certified, certifying, certificate, certification; accredit,
# accredited, accreditation; guarantee, guaranteed, guaranteeing.
CLAIM_WORDS = re.compile(
    r"\b(compl(?:y|ies|ied|ying|ian\w*)|certif\w*|accredit\w*|guarantee\w*)\b",
    re.IGNORECASE,
)
OTHER_PRODUCT = re.compile(r"g[o]audit", re.IGNORECASE)
EM_DASH = "\u2014"


def texts(value: object) -> Iterator[str]:
    """Every string in a value made of dicts, lists and strings."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from texts(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from texts(item)


def wording_problems(values: Iterable[str]) -> list[tuple[str, str]]:
    """(code, message) for each rule a text breaks: claim_word, em_dash, other_product."""
    out: list[tuple[str, str]] = []
    for text in values:
        hit = CLAIM_WORDS.search(text)
        if hit:
            out.append(("claim_word", f"no compliance claims: {hit.group(0)!r} in {text!r}"))
        if EM_DASH in text:
            out.append(("em_dash", f"no em dash: {text!r}"))
        if OTHER_PRODUCT.search(text):
            out.append(("other_product", "no other product's name"))
    return out
