"""Identifiers: 32-character lowercase hex (a UUID without dashes)."""

import re
import uuid

_ID_RE = re.compile(r"[0-9a-f]{32}")


def new_id() -> str:
    return uuid.uuid4().hex


def is_id(value: object) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def normalize_id(value: str) -> str:
    """Accept 32 hex or a dashed UUID in any case; return the 32 hex form or raise ValueError."""
    if not isinstance(value, str):
        raise ValueError("id must be a string")
    text = value.strip().lower()
    if _ID_RE.fullmatch(text):
        return text
    if re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text):
        return text.replace("-", "")
    raise ValueError("not a valid id")
