"""The public API reference (feature 011 T12; FR-011-11; plan A12)."""

import json

from getaudits_platform.public_reference import reference_bytes


def test_the_reference_is_open_without_a_key(public):
    res = public.get("/v1/openapi.json")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/json")
    assert res.content == reference_bytes()
    doc = res.json()
    assert doc["openapi"] == "3.1.0"
    assert "/v1/locations" in doc["paths"]


def test_the_reference_is_not_part_of_its_own_document():
    assert "/v1/openapi.json" not in json.loads(reference_bytes())["paths"]


def test_the_keys_page_gets_the_reference(api, seed_factory):
    world = seed_factory()
    a = world["a"]
    res = api.client.get("/api/platform/api-keys/reference", headers=api.as_user(a, "admin"))
    assert res.status_code == 200
    assert res.content == reference_bytes()
    for kind in ("auditor", "scoped"):
        headers = api.as_user(a, kind)
        assert (
            api.client.get("/api/platform/api-keys/reference", headers=headers).status_code == 403
        )
