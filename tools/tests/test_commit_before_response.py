"""A request's transaction commits before its response is sent (#236).

The services open their transaction in a FastAPI dependency that yields (`tenant_transaction`).
On FastAPI 0.168 a yield dependency's exit code runs after the response is sent unless the
dependency is declared with `scope="function"`; without it a client can be told "created"
before the change is committed, and its next request may not find it.
"""

import asyncio
import importlib
import inspect

import pytest
from fastapi import Depends, FastAPI

SERVICES = (
    "getaudits_actions",
    "getaudits_audits",
    "getaudits_forms",
    "getaudits_platform",
    "getaudits_schedules",
)


def _order(scope: str | None) -> list[str]:
    events: list[str] = []
    app = FastAPI()

    async def transaction():
        yield None
        events.append("commit")

    dep = Depends(transaction, scope=scope) if scope else Depends(transaction)

    @app.post("/thing", status_code=201)
    async def make(_: None = dep) -> dict[str, bool]:
        return {"ok": True}

    async def run() -> None:
        scope_ = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "path": "/thing",
            "raw_path": b"/thing",
            "query_string": b"",
            "headers": [],
            "scheme": "http",
            "server": ("test", 80),
            "client": ("test", 1),
            "root_path": "",
        }

        async def receive() -> dict:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: dict) -> None:
            if message["type"] == "http.response.start":
                events.append("response")

        await app(scope_, receive, send)

    asyncio.run(run())
    return events


def test_function_scope_commits_before_the_response() -> None:
    """Pins FastAPI's behaviour, so an upgrade that changes it fails here first."""
    assert _order("function") == ["commit", "response"]


def _yielding_dependencies(dependant, path: str = "") -> list[tuple[str, object]]:
    found = []
    for dep in dependant.dependencies:
        if inspect.isasyncgenfunction(dep.call) or inspect.isgeneratorfunction(dep.call):
            found.append((f"{path}{dep.call.__module__}.{dep.call.__name__}", dep.scope))
        found += _yielding_dependencies(dep, path)
    return found


def _routes(routes) -> list:
    """Every route, inside included routers too (FastAPI 0.168 wraps them)."""
    out = []
    for route in routes:
        inner = getattr(getattr(route, "original_router", None), "routes", None)
        out += _routes(inner) if inner is not None else [route]
    return out


@pytest.mark.parametrize("service", SERVICES)
def test_every_yield_dependency_commits_before_the_response(service: str) -> None:
    """Every route of every service: request contexts, the third-party context, saved views."""
    app = importlib.import_module(f"{service}.app").create_app()
    checked = 0
    for route in _routes(app.routes):
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        for name, scope in _yielding_dependencies(dependant):
            checked += 1
            assert scope == "function", (
                f"{route.path}: {name} must be declared with Depends(..., scope='function')"
            )
    # The platform service commits inside each handler (`async with request_context`).
    if service != "getaudits_platform":
        assert checked, f"{service} has no request context to check"
