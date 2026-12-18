from fastapi import FastAPI
from fastapi.testclient import TestClient
from getaudits_shared.errors import ApiError, install_error_handlers
from pydantic import BaseModel


class Body(BaseModel):
    name: str


def make_client() -> TestClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/boom")
    def boom():
        raise ApiError(409, "duplicate_code", "Code already used", {"field": "code"})

    @app.get("/crash")
    def crash():
        raise RuntimeError("secret detail")

    @app.post("/echo")
    def echo(body: Body):
        return body

    return TestClient(app, raise_server_exceptions=False)


def check_shape(payload: dict, code: str):
    err = payload["error"]
    assert set(err) == {"code", "message", "details", "requestId"}
    assert err["code"] == code
    assert len(err["requestId"]) >= 8


def test_api_error_shape():
    r = make_client().get("/boom", headers={"x-request-id": "req-12345678"})
    assert r.status_code == 409
    check_shape(r.json(), "duplicate_code")
    assert r.json()["error"]["details"] == {"field": "code"}
    assert r.json()["error"]["requestId"] == "req-12345678"


def test_unknown_route_uses_shared_shape():
    r = make_client().get("/nope")
    assert r.status_code == 404
    check_shape(r.json(), "not_found")


def test_validation_error_is_422_in_shared_shape():
    r = make_client().post("/echo", json={})
    assert r.status_code == 422
    check_shape(r.json(), "validation_error")


def test_unhandled_error_hides_detail():
    r = make_client().get("/crash")
    assert r.status_code == 500
    check_shape(r.json(), "internal_error")
    assert "secret detail" not in r.text
