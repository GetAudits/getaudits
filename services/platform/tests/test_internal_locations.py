"""Platform internal `locations` and the analytics catalogue row (007 T6; FR-007-38 to 40;
plan A6, A13)."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from getaudits_platform.features import (
    BY_FEATURE,
    SERVICE_DIMENSIONS,
    SERVICE_ROWS,
    ceiling_grants,
    full_grants,
)
from getaudits_platform.internal_app import create_platform_internal_app


@pytest.fixture(scope="module")
def tenants(seed_factory):
    return seed_factory()


@pytest.fixture(scope="module")
def client(migrated_db):
    app = create_platform_internal_app(database_url=migrated_db.app_url, open_timeout=5)
    loop = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, backend_options=loop, raise_server_exceptions=False) as c:
        yield c


def call(client, tenant_id, **args):
    return client.post(
        "/invoke", json={"op": "locations", "tenant_id": tenant_id, "args": args}
    ).json()


def tag_id(client, migrated_db, tenant_id, name):
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT id FROM platform.tags WHERE tenant_id = %s AND name = %s", (tenant_id, name)
        ).fetchone()
    return row[0] if row else None


def test_locations_with_company_tags_and_status(client, tenants):
    a, b = tenants["a"], tenants["b"]
    got = call(client, a["tenant_id"])
    assert got["ok"] is True, got
    rows = got["result"]["locations"]
    assert sorted(r["id"] for r in rows) == sorted(a["locations"])
    first = rows[0]
    assert set(first) == {
        "id",
        "code",
        "name",
        "companyId",
        "companyName",
        "timeZone",
        "tags",
        "active",
        "region",
    }
    assert first["tags"][0]["label"] == "demo" and len(first["tags"][0]["id"]) == 32
    assert first["active"] is True
    # The seeded spine is the organisation, so every location sits in its root (009 T11).
    assert first["region"]["name"] == "Global Root"
    assert got["result"]["next"] is None
    assert call(client, b["tenant_id"], ids=a["locations"])["result"]["locations"] == []


def test_locations_filter_by_ids_tags_and_status_with_paging(client, migrated_db, tenants):
    a = tenants["a"]
    one = call(client, a["tenant_id"], ids=[a["locations"][0]])["result"]["locations"]
    assert [r["id"] for r in one] == [a["locations"][0]]
    demo = tag_id(client, migrated_db, a["tenant_id"], "demo")
    tagged = call(client, a["tenant_id"], tag_ids=[demo])["result"]["locations"]
    assert len(tagged) == 2
    assert call(client, a["tenant_id"], tag_ids=["a" * 32])["result"]["locations"] == []
    assert call(client, a["tenant_id"], status="archived")["result"]["locations"] == []
    page = call(client, a["tenant_id"], limit=1)["result"]
    assert len(page["locations"]) == 1 and page["next"] == page["locations"][0]["id"]
    rest = call(client, a["tenant_id"], after=page["next"], limit=1)["result"]
    assert len(rest["locations"]) == 1 and rest["locations"][0]["id"] != page["next"]


@pytest.mark.parametrize(
    "args",
    [{"ids": ["nope"]}, {"tag_ids": "x"}, {"status": "gone"}, {"limit": 0}, {"limit": 5001}],
)
def test_locations_refuse_bad_arguments(client, tenants, args):
    assert call(client, tenants["a"]["tenant_id"], **args)["error"]["code"] == "invalid_request"


def test_analytics_row_replaces_dashboards():
    """A13: read for every tier, full and export for Full; grants carry actions and schedules."""
    assert "feat:dashboards" not in BY_FEATURE
    row = BY_FEATURE["feat:analytics"]
    assert row.entity == "analytics" and not row.coming_soon
    assert dict(row.ceiling) == {"FULL": "full", "LITE": "read", "GUEST": "read"}
    assert dict(row.extras) == {"export": ("FULL",)}
    assert "analytics:portal:export" in full_grants()["feat:analytics"]
    assert ceiling_grants("GUEST")["feat:analytics"] == ("analytics:portal:view",)
    assert SERVICE_ROWS["analytics"] == ("feat:analytics", "feat:actions", "feat:schedules")
    assert SERVICE_DIMENSIONS["analytics"] == (
        "entity_ids",
        "location_ids",
        "checklist_ids",
        "department_ids",
        "checklist_tag_ids",
    )
