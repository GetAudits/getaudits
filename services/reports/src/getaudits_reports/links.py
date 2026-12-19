"""Signed report links (006 T20; plan A17).

A token names one report version of one tenant and when it stops working (7 days). It is an
HMAC-SHA256 over that body with the report link key (Secrets Manager in AWS), so anyone with the
link can fetch that PDF until it expires, and no one can change what it points to.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta

LINK_DAYS = 7
_ID = re.compile(r"^[0-9a-f]{32}$")


class LinkError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(key: bytes, body: str) -> str:
    return _b64(hmac.new(key, body.encode(), hashlib.sha256).digest())


def sign(
    key: bytes, tenant_id: str, audit_id: str, version: int, now: datetime
) -> tuple[str, datetime]:
    """(token, expires at) for one report version."""
    expires = now + timedelta(days=LINK_DAYS)
    body = _b64(
        json.dumps(
            {"t": tenant_id, "a": audit_id, "v": version, "e": int(expires.timestamp())},
            separators=(",", ":"),
        ).encode()
    )
    return f"{body}.{_mac(key, body)}", expires


def verify(key: bytes, token: str, now: datetime) -> tuple[str, str, int]:
    """(tenant id, audit id, version); `LinkError` `link_invalid` or `link_expired`."""
    body, _, mac = token.partition(".")
    if not body or not mac or "." in mac:
        raise LinkError("link_invalid")
    if not hmac.compare_digest(mac, _mac(key, body)):
        raise LinkError("link_invalid")
    try:
        data = json.loads(_unb64(body))
        tenant, audit, version, expires = data["t"], data["a"], data["v"], data["e"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LinkError("link_invalid") from exc
    if not (
        isinstance(tenant, str)
        and _ID.match(tenant)
        and isinstance(audit, str)
        and _ID.match(audit)
        and isinstance(version, int)
        and isinstance(expires, int)
    ):
        raise LinkError("link_invalid")
    if now.timestamp() > expires:
        raise LinkError("link_expired")
    return tenant, audit, version
