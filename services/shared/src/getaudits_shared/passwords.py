"""The password rules, in one place (feature 033; FR-033-16).

They match the sign-in provider's own policy, which has the last word. A page shows `RULES` while
the person types, and the server names the rules a password breaks, never the password.
"""

from __future__ import annotations

import re
from collections.abc import Callable

MIN_LENGTH = 8
MAX_LENGTH = 256
# The characters the sign-in provider counts as symbols.
_SYMBOL = re.compile(r"[\^$*.\[\]{}()?\"!@#%&/\\,><':;|_~`=+\-]")

_CHECKS: tuple[tuple[str, str, Callable[[str], bool]], ...] = (
    ("length", f"At least {MIN_LENGTH} characters", lambda p: MIN_LENGTH <= len(p) <= MAX_LENGTH),
    ("lower", "A small letter", lambda p: re.search(r"[a-z]", p) is not None),
    ("upper", "A capital letter", lambda p: re.search(r"[A-Z]", p) is not None),
    ("number", "A number", lambda p: re.search(r"[0-9]", p) is not None),
    ("symbol", "A symbol, such as ! or #", lambda p: _SYMBOL.search(p) is not None),
)
RULES: tuple[tuple[str, str], ...] = tuple((code, text) for code, text, _ in _CHECKS)


def broken_rules(password: str) -> list[str]:
    """The codes of the rules this password breaks, in the order the page shows them."""
    return [code for code, _, check in _CHECKS if not check(password)]


def broken_text(password: str) -> str:
    """One sentence naming what is missing, or an empty string when nothing is."""
    broken = set(broken_rules(password))
    missing = [text[0].lower() + text[1:] for code, text in RULES if code in broken]
    return f"The password still needs: {'; '.join(missing)}." if missing else ""
