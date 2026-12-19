"""Internal functions between services (006 T1; plan A3; spec Q2)."""

import asyncio
import io
import json

import pytest
from fastapi.testclient import TestClient
from getaudits_shared.ids import new_id
from getaudits_shared.internal import (
    HttpInvokeTransport,
    InternalCallError,
    InternalRefusal,
    InvokeTransport,
    create_internal_app,
)

pytestmark = pytest.mark.anyio


async def _whoami(cur, args):
    await cur.execute("SELECT current_setting('app.tenant_id') AS tenant")
    row = await cur.fetchone()
    return {"tenant": row["tenant"], "echo": args.get("echo")}


async def _refuse(cur, args):
    raise InternalRefusal("not_submitted", "The audit is not submitted.")


async def _crash(cur, args):
    raise RuntimeError("boom")


OPS = {"whoami": _whoami, "refuse": _refuse, "crash": _crash}


@pytest.fixture
def client(pg_url):
    app = create_internal_app("test", OPS, database_url=pg_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}  # psycopg async needs it on Windows
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def test_op_runs_in_the_named_tenant(client):
    tenant = new_id()
    answer = client.post(
        "/invoke", json={"op": "whoami", "tenant_id": tenant, "args": {"echo": 7}}
    ).json()
    assert answer == {"ok": True, "result": {"tenant": tenant, "echo": 7}}


def test_refusal_is_an_answer_not_an_error(client):
    answer = client.post("/invoke", json={"op": "refuse", "tenant_id": new_id()}).json()
    assert answer == {
        "ok": False,
        "error": {"code": "not_submitted", "message": "The audit is not submitted."},
    }


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"op": "nope", "tenant_id": "a" * 32}, "unknown_op"),
        ({"op": "whoami", "tenant_id": "x' OR 1=1 --"}, "invalid_tenant"),
        ({"op": "whoami"}, "invalid_request"),
        ({"op": "whoami", "tenant_id": "a" * 32, "args": [1]}, "invalid_request"),
    ],
)
def test_bad_requests_are_refused(client, body, code):
    answer = client.post("/invoke", json=body).json()
    assert answer["ok"] is False
    assert answer["error"]["code"] == code


def test_an_unexpected_failure_is_a_server_error(client):
    response = client.post("/invoke", json={"op": "crash", "tenant_id": new_id()})
    assert response.status_code == 500


class FakeLambda:
    def __init__(self, answer, function_error=None):
        self.answer, self.function_error, self.calls = answer, function_error, []

    def invoke(self, **kwargs):
        self.calls.append(kwargs)

        out = {"StatusCode": 200, "Payload": io.BytesIO(json.dumps(self.answer).encode())}
        if self.function_error:
            out["FunctionError"] = self.function_error
        return out


async def test_invoke_transport_calls_the_function_and_returns_the_result():
    fake = FakeLambda({"ok": True, "result": {"n": 1}})
    transport = InvokeTransport("getaudits-dev-audits-internal", client=fake)
    tenant = new_id()
    assert await transport.call("submitted_audit", tenant, audit_id="a" * 32) == {"n": 1}
    call = fake.calls[0]
    assert call["FunctionName"] == "getaudits-dev-audits-internal"
    assert call["InvocationType"] == "RequestResponse"
    assert json.loads(call["Payload"]) == {
        "op": "submitted_audit",
        "tenant_id": tenant,
        "args": {"audit_id": "a" * 32},
    }


async def test_invoke_transport_raises_refusals_and_function_errors():
    refused = InvokeTransport(
        "f", client=FakeLambda({"ok": False, "error": {"code": "c", "message": "m"}})
    )
    with pytest.raises(InternalRefusal) as caught:
        await refused.call("op", new_id())
    assert caught.value.code == "c"
    broken = InvokeTransport(
        "f", client=FakeLambda({"errorMessage": "x"}, function_error="Unhandled")
    )
    with pytest.raises(InternalCallError):
        await broken.call("op", new_id())


async def test_http_invoke_transport_posts_only_to_this_machine():
    with pytest.raises(ValueError, match="this machine"):
        HttpInvokeTransport("http://example.com:8721/invoke")
    seen = []

    def post(url, body):
        seen.append((url, json.loads(body)))
        return {"ok": True, "result": [1, 2]}

    transport = HttpInvokeTransport("http://127.0.0.1:8721/invoke", post=post)
    assert await transport.call("recipients", "b" * 32, role_ids=[]) == [1, 2]
    assert seen[0][1]["op"] == "recipients"
