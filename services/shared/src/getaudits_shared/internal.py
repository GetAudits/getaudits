"""Internal functions: one service asks another for data it owns (006 plan A3; spec Q2; ADR-002).

A service that owns data another service needs (for example audits' submitted answers for a
report, or platform's recipients for a notification) runs `create_internal_app` with named
operations. In AWS this app is its own Lambda function behind the Lambda Web Adapter's
pass-through path (`/invoke`); it is never behind API Gateway or CloudFront, and only the callers
the infrastructure names may invoke it (`lambda:InvokeFunction`), so the app has no auth layer of
its own. Locally the caller posts to `127.0.0.1:<port>/invoke`, and other hosts are refused.

Each request names a tenant and runs in that tenant's transaction as the service's app role, so
row-level security still limits what an operation can read. An operation refuses with
`InternalRefusal`, which the caller receives as the same exception.

Request: `{"op": str, "tenant_id": str, "args": {...}}`.
Answer: `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code": str, "message": str}}`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

from getaudits_shared.db import make_pool, tenant_transaction, validate_tenant_id

log = logging.getLogger("getaudits_shared.internal")
Op = Callable[[AsyncCursor, dict[str, Any]], Awaitable[Any]]
OPEN_TIMEOUT_SECONDS = 20.0


class InternalRefusal(Exception):  # noqa: N818  (a refusal is an answer, not a fault)
    """An operation's deliberate no, with a stable code the caller can act on."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class InternalCallError(RuntimeError):
    """The other service failed or answered something unreadable; the caller should retry."""


def _refusal(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def create_internal_app(
    name: str,
    ops: Mapping[str, Op],
    *,
    database_url: str | None = None,
    pool_factory: Callable[[str], AsyncConnectionPool] | None = None,
    open_timeout: float = OPEN_TIMEOUT_SECONDS,
) -> FastAPI:
    """The internal function's app: POST /invoke runs one named operation."""
    url = database_url if database_url is not None else os.environ.get("GETAUDITS_DATABASE_URL", "")
    factory = pool_factory or (lambda u: make_pool(conninfo=u, min_size=1, max_size=2))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = factory(url)
        await pool.open(wait=True, timeout=open_timeout)
        app.state.pool = pool
        try:
            yield
        finally:
            await pool.close()

    app = FastAPI(
        title=f"GetAudits {name} internal", docs_url=None, redoc_url=None, lifespan=lifespan
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/invoke")
    async def invoke(request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
        except ValueError:
            return _refusal("invalid_request", "The request is not JSON.")
        if not isinstance(body, dict):
            return _refusal("invalid_request", "The request must be an object.")
        op_name, tenant, args = body.get("op"), body.get("tenant_id"), body.get("args", {})
        if not isinstance(tenant, str) or not isinstance(args, dict):
            return _refusal("invalid_request", "tenant_id and args are required.")
        op = ops.get(op_name) if isinstance(op_name, str) else None
        if op is None:
            return _refusal("unknown_op", f"{name} has no operation {op_name!r}.")
        try:
            tenant_id = validate_tenant_id(tenant)
        except ValueError:
            return _refusal("invalid_tenant", "tenant_id is not a valid id.")
        try:
            async with tenant_transaction(request.app.state.pool, tenant_id) as cur:
                result = await op(cur, args)
        except InternalRefusal as refusal:
            return _refusal(refusal.code, refusal.message)
        return {"ok": True, "result": jsonable_encoder(result)}

    return app


def _read_answer(answer: Any) -> Any:
    if not isinstance(answer, dict) or not isinstance(answer.get("ok"), bool):
        raise InternalCallError("unreadable answer from an internal function")
    if answer["ok"]:
        return answer.get("result")
    error = answer.get("error") or {}
    raise InternalRefusal(str(error.get("code", "refused")), str(error.get("message", "")))


def _request(op: str, tenant_id: str, args: Mapping[str, Any]) -> str:
    return json.dumps({"op": op, "tenant_id": tenant_id, "args": dict(args)}, default=str)


class InvokeTransport:
    """AWS: invoke the other service's internal function directly (RequestResponse)."""

    def __init__(self, function_name: str, client: Any | None = None) -> None:
        self.function_name = function_name
        if client is None:
            import boto3  # only where AWS is used

            client = boto3.client("lambda")
        self.client = client

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        response = await asyncio.to_thread(
            self.client.invoke,
            FunctionName=self.function_name,
            InvocationType="RequestResponse",
            Payload=_request(op, tenant_id, args),
        )
        raw = response["Payload"].read()
        if response.get("FunctionError"):
            log.error("internal function %s failed: %s", self.function_name, raw[:500])
            raise InternalCallError(f"{self.function_name} failed")
        try:
            answer = json.loads(raw or b"null")
        except ValueError as exc:
            raise InternalCallError("unreadable answer from an internal function") from exc
        return _read_answer(answer)


def _post_json(url: str, body: str) -> Any:
    request = urllib.request.Request(  # noqa: S310  (host checked in HttpInvokeTransport)
        url, data=body.encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
        return json.loads(answer.read() or b"null")


class HttpInvokeTransport:
    """Local runs: post to the other service's internal app on this machine only."""

    def __init__(self, url: str, post: Callable[[str, str], Any] = _post_json) -> None:
        if not url.startswith(("http://127.0.0.1:", "http://localhost:")):
            raise ValueError("internal calls go only to this machine when run locally")
        self.url = url
        self.post = post

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        try:
            answer = await asyncio.to_thread(self.post, self.url, _request(op, tenant_id, args))
        except OSError as exc:
            raise InternalCallError(f"{self.url} did not answer") from exc
        return _read_answer(answer)
