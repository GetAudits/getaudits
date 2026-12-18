from fastapi.testclient import TestClient
from getaudits_platform.app import create_app


def client() -> TestClient:
    return TestClient(create_app())


def test_health_is_200_without_auth():
    r = client().get("/api/platform/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_unknown_route_uses_the_shared_error_shape():
    r = client().get("/api/platform/nope")
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "not_found"
    assert set(err) == {"code", "message", "details", "requestId"}


def test_route_outside_the_prefix_is_not_served():
    assert client().get("/health").status_code == 404
