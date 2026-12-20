"""API key format, hashing and permissions (feature 011 T1; FR-011-02, 04; plan A1, A2, A6)."""

import re

import pytest
from getaudits_platform.api_keys import (
    PERMISSION_ACTIONS,
    PERMISSIONS,
    ApiGatewayKeys,
    NoGatewayKeys,
    actions_for_permissions,
    gateway_key_value,
    hash_key,
    matches,
    new_key,
    parse_prefix,
)


def test_a_new_key_has_the_documented_format_and_a_matching_hash():
    key = new_key()
    assert re.fullmatch(r"ga_[0-9a-f]{8}_[A-Za-z0-9_-]{43}", key.secret)
    assert key.prefix == key.secret[3:11]
    assert key.secret_hash == hash_key(key.secret)
    assert re.fullmatch(r"[0-9a-f]{64}", key.secret_hash)
    assert key.secret not in key.secret_hash


def test_keys_are_random():
    assert len({new_key().secret for _ in range(50)}) == 50


def test_parse_prefix_accepts_only_well_formed_keys():
    key = new_key()
    assert parse_prefix(key.secret) == key.prefix
    for bad in ("", "ga_", "Bearer x", key.secret[:-1], key.secret + "x", "gb" + key.secret[2:]):
        assert parse_prefix(bad) is None


def test_matches_compares_hashes_of_the_whole_key():
    key = new_key()
    assert matches(key.secret, key.secret_hash)
    assert not matches(new_key().secret, key.secret_hash)
    assert not matches(key.secret, None)


def test_every_permission_maps_to_grant_actions():
    assert set(PERMISSION_ACTIONS) == set(PERMISSIONS)
    assert actions_for_permissions(["reporting:read"]) == {
        "audit:api:read",
        "action:api:read",
        "analytics:api:read",
    }
    assert actions_for_permissions(["actions:write", "schedules:read"]) == {
        "action:api:write",
        "schedule:api:read",
    }
    assert actions_for_permissions(["locations:write", "users:write", "departments:write"]) == {
        "location:api:write",
        "user:api:write",
        "department:api:write",
    }
    with pytest.raises(KeyError):
        actions_for_permissions(["everything"])


def test_the_gateway_key_value_is_a_64_character_hash_of_the_key_id():
    value = gateway_key_value("a" * 32)
    assert re.fullmatch(r"[0-9a-f]{64}", value)
    assert value == gateway_key_value("a" * 32) != gateway_key_value("b" * 32)


class FakeApiGateway:
    def __init__(self):
        self.calls = []

    def get_usage_plans(self, **kw):
        self.calls.append(("get_usage_plans", kw))
        if "position" not in kw:
            return {"items": [{"id": "other", "name": "elsewhere"}], "position": "p2"}
        return {"items": [{"id": "plan1", "name": "getaudits-dev-public"}]}

    def create_api_key(self, **kw):
        self.calls.append(("create_api_key", kw))
        return {"id": "gw123"}

    def create_usage_plan_key(self, **kw):
        self.calls.append(("create_usage_plan_key", kw))

    def update_api_key(self, **kw):
        self.calls.append(("update_api_key", kw))


def test_api_gateway_keys_register_in_the_plan_and_disable_on_revoke():
    client = FakeApiGateway()
    gateway = ApiGatewayKeys(client, "getaudits-dev-public")
    key_id = "c" * 32
    assert gateway.register(key_id, tenant_id="d" * 32) == "gw123"
    create = client.calls[0][1]
    assert create["value"] == gateway_key_value(key_id) and create["enabled"] is True
    # The plan is found by name across pages, once.
    assert [c[0] for c in client.calls[1:3]] == ["get_usage_plans", "get_usage_plans"]
    assert client.calls[3] == (
        "create_usage_plan_key",
        {"usagePlanId": "plan1", "keyId": "gw123", "keyType": "API_KEY"},
    )
    assert gateway.register("e" * 32, tenant_id="d" * 32) == "gw123"
    assert [c[0] for c in client.calls[4:]] == ["create_api_key", "create_usage_plan_key"]
    gateway.disable("gw123")
    assert client.calls[-1] == (
        "update_api_key",
        {
            "apiKey": "gw123",
            "patchOperations": [{"op": "replace", "path": "/enabled", "value": "false"}],
        },
    )


def test_a_missing_usage_plan_is_an_error_and_the_key_is_not_left_behind():
    class NoPlans(FakeApiGateway):
        def get_usage_plans(self, **kw):
            return {"items": []}

        def delete_api_key(self, **kw):
            self.calls.append(("delete_api_key", kw))

    client = NoPlans()
    with pytest.raises(RuntimeError, match="not found"):
        ApiGatewayKeys(client, "getaudits-dev-public").register("c" * 32, tenant_id="d" * 32)
    assert client.calls[-1] == ("delete_api_key", {"apiKey": "gw123"})


def test_without_a_usage_plan_the_gateway_step_is_skipped():
    gateway = NoGatewayKeys()
    assert gateway.register("c" * 32, tenant_id="d" * 32) is None
    gateway.disable(None)
