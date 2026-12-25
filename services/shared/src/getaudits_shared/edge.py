"""One guard in front of every service's routes (feature 026 T1; FR-026-01 to 05).

It answers three questions before a route runs, in GetAudits' own code:

1. Did the request come through the site? CloudFront adds a secret header (`EDGE_HEADER`) to each
   request it forwards, so a call straight to a service's own address is refused.
2. Did a page of the site send it? Browsers say where a request comes from (`Sec-Fetch-Site`,
   `Origin`, `Referer`) and page scripts cannot change those headers. A copy of the site's
   JavaScript run from another address opens, but its calls are refused.
3. Is one address sending too much? A count per address and minute, kept in this process. Each
   running copy of a service counts on its own, so it is a brake and not an exact limit.

A program can send any header it likes, so rule 2 stops copies of the site and simple scripts,
not a determined attacker. What protects the data is unchanged: every route needs a signed token,
and the server checks what that person may do.

Each rule is off until its setting is present, so tests and single services run without it:
`GETAUDITS_EDGE_SECRET` (more than one, separated by commas, while a secret is being changed),
`GETAUDITS_EDGE_ORIGIN` (the site's address or addresses) and `GETAUDITS_EDGE_PER_MINUTE`.
"""

from __future__ import annotations

import hmac
import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from getaudits_shared.errors import error_body
from getaudits_shared.ids import new_id

log = logging.getLogger(__name__)

EDGE_HEADER = "x-getaudits-edge"
VISITOR_HEADER = "x-getaudits-visitor"
MINUTE = 60.0


def _listed(value: str) -> tuple[str, ...]:
    return tuple(part.strip().rstrip("/") for part in value.split(",") if part.strip())


@dataclass(frozen=True)
class EdgeRules:
    secrets: tuple[str, ...] = ()
    origins: tuple[str, ...] = ()
    per_minute: int = 0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> EdgeRules:
        env = os.environ if env is None else env
        return cls(
            secrets=_listed(env.get("GETAUDITS_EDGE_SECRET", "")),
            origins=_listed(env.get("GETAUDITS_EDGE_ORIGIN", "")),
            per_minute=int(env.get("GETAUDITS_EDGE_PER_MINUTE") or 0),
        )


def visitor_address(headers: Mapping[str, str], fallback: str | None) -> str:
    """The address a request really came from.

    CloudFront writes it in `VISITOR_HEADER`, over anything the caller sent. Without that header,
    the entry CloudFront added to `X-Forwarded-For` is the last but one (the API gateway adds
    CloudFront's own after it); earlier entries are whatever the caller typed.
    """
    visitor = (headers.get(VISITOR_HEADER) or "").strip()
    if visitor:
        return visitor
    entries = [e.strip() for e in (headers.get("x-forwarded-for") or "").split(",") if e.strip()]
    if entries:
        return entries[-2] if len(entries) > 1 else entries[0]
    return fallback or "unknown"


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def from_site(headers: Mapping[str, str], origins: tuple[str, ...]) -> bool:
    """Whether a page of the site sent the request (FR-026-02)."""
    origin, referer = headers.get("origin"), headers.get("referer")
    if origin is not None and origin not in origins:
        return False
    if referer and _origin_of(referer) not in origins:
        return False
    fetch_site = headers.get("sec-fetch-site")
    if fetch_site is not None:
        return fetch_site == "same-origin"
    # Browsers from before Sec-Fetch-Site still send one of these from a page.
    return bool(origin or referer)


class Counter:
    """Requests per address in the current minute. Starting afresh each minute also bounds how
    many addresses are remembered."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.clock = clock
        self.started = clock()
        self.seen: dict[str, int] = {}

    def wait(self, address: str) -> int:
        """0 to go ahead, else the seconds until the next minute starts."""
        now = self.clock()
        if now - self.started >= MINUTE:
            self.started, self.seen = now, {}
        count = self.seen.get(address, 0) + 1
        self.seen[address] = count
        return 0 if count <= self.limit else max(1, int(MINUTE - (now - self.started)) + 1)


def _listed_path(path: str, paths: tuple[str, ...]) -> bool:
    """An entry that ends with "/" covers everything under it."""
    return any(path == p or (p.endswith("/") and path.startswith(p)) for p in paths)


class EdgeGuard:
    """ASGI middleware, so streamed answers pass through it untouched."""

    def __init__(
        self,
        app: ASGIApp,
        rules: EdgeRules,
        open_paths: tuple[str, ...] = (),
        site_free_paths: tuple[str, ...] = (),
    ) -> None:
        self.app = app
        self.rules = rules
        self.open_paths = open_paths
        self.site_free_paths = site_free_paths
        self.counter = Counter(rules.per_minute) if rules.per_minute else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            refusal = self._refusal(scope)
            if refusal is not None:
                await refusal(scope, receive, send)
                return
        await self.app(scope, receive, send)

    def _refusal(self, scope: Scope) -> JSONResponse | None:
        path = scope["path"]
        if _listed_path(path, self.open_paths):
            return None
        headers = Headers(scope=scope)
        if self.rules.secrets:
            sent = headers.get(EDGE_HEADER, "").encode()
            # Every secret is compared, so the time taken says nothing about which one is close.
            if not any([hmac.compare_digest(sent, s.encode()) for s in self.rules.secrets]):
                return _answer(headers, 403, "not_from_site", path)
        if self.counter is not None:
            client = scope.get("client")
            wait = self.counter.wait(visitor_address(headers, client[0] if client else None))
            if wait:
                return _answer(headers, 429, "too_many_requests", path, retry_after=wait)
        if (
            self.rules.origins
            and not _listed_path(path, self.site_free_paths)
            and not from_site(headers, self.rules.origins)
        ):
            return _answer(headers, 403, "not_from_site", path)
        return None


MESSAGES = {
    "not_from_site": "Open GetAudits in a browser to use it. Other systems use the public API.",
    "too_many_requests": "Too many requests. Wait a minute and try again.",
}


def _answer(
    headers: Mapping[str, str], status: int, code: str, path: str, retry_after: int = 0
) -> JSONResponse:
    # The address is personal data, so it is not written to the log.
    log.warning("refused %s: %s", path, code)
    request_id = headers.get("x-request-id") or new_id()
    extra: dict[str, Any] = {"Retry-After": str(retry_after)} if retry_after else {}
    return JSONResponse(
        status_code=status,
        content=error_body(code, MESSAGES[code], None, request_id),
        headers={"x-request-id": request_id, **extra},
    )


def install_edge_guard(
    app: FastAPI,
    prefix: str,
    *,
    open_paths: tuple[str, ...] = (),
    site_free_paths: tuple[str, ...] = (),
    rules: EdgeRules | None = None,
) -> None:
    """Guard an app whose routes start with `prefix`.

    `open_paths` skip every rule: the health check (the platform that runs the service calls it),
    and `/local-files/`, which exists only on a developer's machine. `site_free_paths` must come
    through the site but not from a page, such as a payment provider's webhook or a link in an
    email. An entry that ends with "/" covers everything under it.
    """
    app.add_middleware(
        EdgeGuard,
        rules=rules if rules is not None else EdgeRules.from_env(),
        open_paths=(f"{prefix}/health", f"{prefix}/local-files/", *open_paths),
        site_free_paths=site_free_paths,
    )
