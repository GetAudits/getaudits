"""010 T9: the tenant's AI switch in `/me` (FR-010-01, 02; AC-010-01).

Copilot owns the switch and reports each change as `ai.setting_changed`; platform keeps the
latest, and `/me` leaves Copilot out of the entitlement while AI is off, so the host shows no
Copilot menu item, and tells the remotes through `flags.ai`.
"""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.consumer_app import create_platform_consumer_app
from getaudits_shared.ai import NOTICE_VERSION
from getaudits_shared.ids import new_id

ME = "/api/platform/me"
COPILOT = "feat:copilot"


@pytest.fixture(scope="module")
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture(scope="module")
def consumer(migrated_db):
    app = create_platform_consumer_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def changed(tenant_id, enabled, at, version=NOTICE_VERSION):
    return {
        "id": new_id(),
        "kind": "ai.setting_changed",
        "tenant_id": tenant_id,
        "at": at,
        "producer": "copilot",
        "data": {
            "enabled": enabled,
            "notice_version": version if enabled else None,
            "changed_at": at,
        },
    }


def deliver(consumer, *events):
    records = [{"messageId": e["id"], "body": json.dumps(e)} for e in events]
    r = consumer.post("/events", json={"Records": records})
    assert r.status_code == 200, r.text
    return r.json()["batchItemFailures"]


def entitlement(api, tenant, kind="admin"):
    r = api.client.get(ME, headers=api.as_user(tenant, kind))
    assert r.status_code == 200, r.text
    return r.json()["entitlement"]


def test_fr_010_02_copilot_is_left_out_while_ai_is_off(api, tenants):
    # A new tenant: AI is off, so neither the menu item nor the AI entry points show.
    for kind in ("admin", "auditor"):
        ent = entitlement(api, tenants["a"], kind)
        assert ent["flags"] == {"ai": False}
        assert COPILOT not in ent["policies"]
    # The AI settings row stays, so an administrator can turn AI on.
    assert "feat:ai_settings" in entitlement(api, tenants["a"])["policies"]


def test_turning_ai_on_and_off_shows_and_hides_copilot(api, tenants, consumer):
    tenant = tenants["b"]
    assert deliver(consumer, changed(tenant["tenant_id"], True, "2027-01-06T09:00:00+00:00")) == []
    for kind in ("admin", "auditor"):
        ent = entitlement(api, tenant, kind)
        assert ent["flags"] == {"ai": True}
        assert "copilot:portal:view" in ent["policies"][COPILOT]["actionScopes"]

    # A late delivery of an older change does not turn AI back off.
    assert deliver(consumer, changed(tenant["tenant_id"], False, "2027-01-06T08:00:00+00:00")) == []
    assert entitlement(api, tenant)["flags"] == {"ai": True}

    assert deliver(consumer, changed(tenant["tenant_id"], False, "2027-01-06T10:00:00+00:00")) == []
    ent = entitlement(api, tenant)
    assert ent["flags"] == {"ai": False} and COPILOT not in ent["policies"]


def test_an_older_notice_counts_as_off(api, seed_factory, consumer):
    tenant = seed_factory()["a"]
    stale = changed(tenant["tenant_id"], True, "2027-01-06T09:00:00+00:00", version="0")
    assert deliver(consumer, stale) == []
    assert entitlement(api, tenant)["flags"] == {"ai": False}


def test_a_switch_turned_on_without_a_notice_is_refused(seed_factory, consumer):
    tenant = seed_factory()["a"]
    event = changed(tenant["tenant_id"], True, "2027-01-06T09:00:00+00:00")
    event["data"]["notice_version"] = None
    assert deliver(consumer, event) == [{"itemIdentifier": event["id"]}]
