"""The link in an invitation (feature 033 T2; FR-033-01; AC-033-04, 05, 12).

`<site>/join#<tenant id>.<secret>`. The part after `#` never leaves the browser until the page
sends it in a request body, so it is in no server log and no `Referer` header. The tenant id says
where to look, so no search across tenants is needed; it is not a secret and proves nothing. The
secret is 32 random bytes. Only a keyed hash of it is stored.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field

_LINK = re.compile(r"([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")


@dataclass(frozen=True)
class Links:
    key: str = field(repr=False)
    origin: str

    def __post_init__(self) -> None:
        if len(self.key) < 32:
            raise ValueError("the link key must have at least 32 characters")

    def hash(self, value: str) -> str:
        return hmac.new(self.key.encode(), value.encode(), hashlib.sha256).hexdigest()

    def new(self, tenant_id: str) -> tuple[str, str]:
        """A new link and the hash to store for it."""
        secret = secrets.token_urlsafe(32)
        return f"{self.origin.rstrip('/')}/join#{tenant_id}.{secret}", self.hash(secret)

    def read(self, text: str) -> tuple[str, str] | None:
        """The tenant and the secret's hash, or None for anything that is not a link's end."""
        found = _LINK.fullmatch(text.strip())
        return (found[1], self.hash(found[2])) if found else None
