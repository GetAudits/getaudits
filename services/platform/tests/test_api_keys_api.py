"""API keys API (feature 011 T1; FR-011-01, 02, 04, 05; AC-011-05; plan A1, A6)."""

import pytest
from getaudits_platform.api_keys import (
    MAX_ACTIVE_KEYS,
    NoGatewayKeys,
    gateway_key_value,
    hash_key,
    matches,
)
from getaudits_shared.ids import new_id
from psycopg import sql

BASE = "/api/platform/api-keys"


@pytest.fixture
def world(seed_factory):
    # Fresh tenants per test: keys count against a per tenant limit.
    return seed_factory()


class RecordingGateway:
    def __init__(self, fail: bool = False):
        self.registered: list[tuple[str, str]] = []
        self.disabled: list[str] = []
        self.fail = fail

    def register(self, key_id, *, tenant_id):
        if self.fail:
            raise RuntimeError("gateway down")
        self.registered.append((key_id, tenant_id))
        return f"gw-{key_id[:6]}"

    def disable(self, gateway_key_id):
        self.disabled.append(gateway_key_id)


@pytest.fixture
def gateway(api):
    recording = RecordingGateway()
    api.client.app.state.gateway_keys = recording
    yield recording
    api.client.app.state.gateway_keys = NoGatewayKeys()


def _row(db, tenant_id: str, key_id: str) -> dict:
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute("SELECT * FROM platform.api_keys WHERE id = %s", (key_id,))
        names = [c.name for c in cur.description]
        return dict(zip(names, cur.fetchone(), strict=True))


def _activity(db, tenant_id: str, key_id: str) -> list:
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        return conn.execute(
            "SELECT action, before::text, after::text FROM platform.activity_log"
            " WHERE entity_type = 'api_key' AND entity_id = %s ORDER BY at, id",
            (key_id,),
        ).fetchall()


def _create(api, tenant, **over):
    body = {"name": f"BI export {new_id()[:6]}", "permissions": ["reporting:read"], **over}
    return api.client.post(BASE, json=body, headers=api.as_user(tenant, "admin"))


def test_create_returns_the_secret_once_and_stores_only_its_hash(api, migrated_db, world, gateway):
    a = world["a"]
    res = _create(api, a, permissions=["reporting:read", "actions:write", "reporting:read"])
    assert res.status_code == 201, res.text
    body = res.json()
    secret, key = body["secret"], body["key"]
    assert secret.startswith(f"ga_{key['prefix']}_")
    assert key["status"] == "active" and key["createdByName"]
    assert key["permissions"] == ["actions:write", "reporting:read"]
    row = _row(migrated_db, a["tenant_id"], key["id"])
    assert row["secret_hash"] == hash_key(secret)
    assert secret not in str(row.values())
    assert row["gateway_key_id"] == f"gw-{key['id'][:6]}"
    assert gateway.registered == [(key["id"], a["tenant_id"])]
    # The list never shows a secret or a hash.
    listed = api.client.get(BASE, headers=api.as_user(a, "admin")).json()
    assert [k["id"] for k in listed["items"]] == [key["id"]]
    assert secret not in str(listed) and row["secret_hash"] not in str(listed)
    assert listed["limits"] == {
        "perSecond": 10,
        "burst": 20,
        "perDay": 100000,
        "maxActiveKeys": MAX_ACTIVE_KEYS,
        "bestEffort": True,
    }
    log = _activity(migrated_db, a["tenant_id"], key["id"])
    assert [entry[0] for entry in log] == ["create"]
    assert row["secret_hash"] not in str(log) and secret not in str(log)


def test_rotation_keeps_the_old_secret_for_24_hours(api, migrated_db, world, gateway):
    a = world["a"]
    first = _create(api, a).json()
    key_id = first["key"]["id"]
    res = api.client.post(f"{BASE}/{key_id}/rotate", headers=api.as_user(a, "admin"))
    assert res.status_code == 200, res.text
    second = res.json()
    assert second["secret"] != first["secret"]
    assert second["key"]["prefix"] == first["key"]["prefix"]
    assert second["key"]["previousSecretUntil"]
    row = _row(migrated_db, a["tenant_id"], key_id)
    assert matches(second["secret"], row["secret_hash"])
    assert matches(first["secret"], row["previous_hash"])
    hours = (row["previous_until"] - row["updated_at"]).total_seconds() / 3600
    assert 23.9 < hours <= 24.1
    assert gateway.registered == [(key_id, a["tenant_id"])]  # the same gateway key stays
    log = _activity(migrated_db, a["tenant_id"], key_id)
    assert [entry[0] for entry in log] == ["create", "rotate"]


def test_revoke_stops_the_key_and_disables_its_gateway_key(api, migrated_db, world, gateway):
    a = world["a"]
    key = _create(api, a).json()["key"]
    api.client.post(f"{BASE}/{key['id']}/rotate", headers=api.as_user(a, "admin"))
    res = api.client.post(f"{BASE}/{key['id']}/revoke", headers=api.as_user(a, "admin"))
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "revoked" and res.json()["previousSecretUntil"] is None
    row = _row(migrated_db, a["tenant_id"], key["id"])
    assert row["revoked_at"] and row["previous_hash"] is None
    assert gateway.disabled == [f"gw-{key['id'][:6]}"]
    # Revoking again changes nothing; a revoked key cannot be rotated.
    again = api.client.post(f"{BASE}/{key['id']}/revoke", headers=api.as_user(a, "admin"))
    assert again.status_code == 200 and gateway.disabled == [f"gw-{key['id'][:6]}"]
    rot = api.client.post(f"{BASE}/{key['id']}/rotate", headers=api.as_user(a, "admin"))
    assert rot.status_code == 409 and rot.json()["error"]["code"] == "key_not_active"
    # The name is free again once the key is revoked.
    assert _create(api, a, name=key["name"]).status_code == 201


def test_names_are_unique_among_active_keys(api, world):
    a = world["a"]
    first = _create(api, a, name="Helpdesk")
    assert first.status_code == 201
    clash = _create(api, a, name=" helpdesk ")
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "name_taken"
    # Another tenant may use the same name.
    assert _create(api, world["b"], name="Helpdesk").status_code == 201


def test_a_tenant_has_at_most_20_active_keys(api, world):
    a = world["a"]
    for i in range(MAX_ACTIVE_KEYS):
        assert _create(api, a, name=f"Key {i}").status_code == 201
    over = _create(api, a, name="One too many")
    assert over.status_code == 409 and over.json()["error"]["code"] == "key_limit_reached"


def test_permissions_scope_and_expiry_are_checked(api, world):
    a, b = world["a"], world["b"]
    assert _create(api, a, permissions=[]).status_code == 422
    assert _create(api, a, permissions=["everything"]).status_code == 422
    ok = _create(api, a, companyIds=a["companies"][:1], locationIds=a["locations"][:1])
    assert ok.status_code == 201, ok.text
    assert ok.json()["key"]["locationIds"] == a["locations"][:1]
    other = _create(api, a, locationIds=b["locations"][:1])
    assert other.status_code == 422 and other.json()["error"]["code"] == "unknown_location"
    for when in ("2000-01-01T00:00:00Z", "2099-01-01T00:00:00Z", "2030-01-01T00:00:00"):
        res = _create(api, a, expiresAt=when)
        assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_expiry", when


def test_only_configuration_full_access_manages_keys(api, world):
    a = world["a"]
    key = _create(api, a).json()["key"]
    for kind in ("auditor", "scoped"):
        headers = api.as_user(a, kind)
        assert api.client.get(BASE, headers=headers).status_code == 403
        assert api.client.post(BASE, json={"name": "x"}, headers=headers).status_code in (403, 422)
        res = api.client.post(f"{BASE}/{key['id']}/revoke", headers=headers)
        assert res.status_code == 403


def test_a_key_of_another_tenant_is_not_found(api, world):
    key = _create(api, world["a"]).json()["key"]
    b = api.as_user(world["b"], "admin")
    assert api.client.post(f"{BASE}/{key['id']}/revoke", headers=b).status_code == 404
    assert api.client.post(f"{BASE}/{key['id']}/rotate", headers=b).status_code == 404
    assert api.client.get(BASE, headers=b).json()["items"] == []


def test_when_the_gateway_fails_no_key_is_created(api, world):
    a = world["a"]
    api.client.app.state.gateway_keys = RecordingGateway(fail=True)
    try:
        res = _create(api, a, name="Will fail")
    finally:
        api.client.app.state.gateway_keys = NoGatewayKeys()
    assert res.status_code == 503 and res.json()["error"]["code"] == "gateway_unavailable"
    assert api.client.get(BASE, headers=api.as_user(a, "admin")).json()["items"] == []


def test_without_a_usage_plan_keys_still_work(api, migrated_db, world):
    res = _create(api, world["a"])
    assert res.status_code == 201
    row = _row(migrated_db, world["a"]["tenant_id"], res.json()["key"]["id"])
    assert row["gateway_key_id"] is None
    assert len(gateway_key_value(row["id"])) == 64
