"""Plan risk R5: nothing may pin an RDS Proxy connection."""

import re
from pathlib import Path

SERVICES = Path(__file__).resolve().parents[2]
FORBIDDEN = {
    "set_config": re.compile(r"set_config\s*\(", re.IGNORECASE),
    "plain SET (session scope)": re.compile(r"""["']SET\s+(?!LOCAL\b)\w""", re.I),
    "BYPASSRLS": re.compile(r"(?<!NO)BYPASSRLS"),
}


def source_files():
    for root in SERVICES.glob("*/src"):
        yield from root.rglob("*.py")


def test_there_is_source_to_scan():
    assert any(p.name == "db.py" for p in source_files())


def test_no_set_config_plain_set_or_bypassrls_in_source():
    hits = []
    for path in source_files():
        text = path.read_text(encoding="utf-8")
        for label, pattern in FORBIDDEN.items():
            if pattern.search(text):
                hits.append(f"{path.name}: {label}")
    assert hits == []


def test_pool_turns_prepared_statements_off():
    text = (SERVICES / "shared/src/getaudits_shared/db.py").read_text(encoding="utf-8")
    assert '"prepare_threshold": None' in text
