"""Activity log rows for company and location changes (FR-001-15, AC-001-09)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import sql

COMPANIES = "/api/platform/companies"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def log_rows(db, tenant_id: str, entity_id: str) -> list[tuple]:
    with db.admin() as conn:
        return conn.execute(
            "SELECT action, user_id, tenant_id, at, before, after, request_id"
            " FROM platform.activity_log WHERE tenant_id = %s AND entity_id = %s ORDER BY at",
            (tenant_id, entity_id),
        ).fetchall()


def test_company_create_update_archive_are_logged(api, world, migrated_db):
    a = world["a"]
    h = {**api.as_user(a, "admin"), "X-Request-Id": "req-company-1"}
    created = api.client.post(COMPANIES, json={"name": "Logged Co"}, headers=h).json()
    url = f"{COMPANIES}/{created['id']}"
    api.client.put(url, json={"name": "Logged Co 2"}, headers=h)
    api.client.post(f"{url}/archive", headers=h)

    rows = log_rows(migrated_db, a["tenant_id"], created["id"])
    assert [r[0] for r in rows] == ["create", "update", "archive"]
    for action, user_id, tenant_id, at, _before, _after, request_id in rows:
        assert user_id == a["users"]["admin"]["id"], action
        assert tenant_id == a["tenant_id"]
        assert at.utcoffset() == timedelta(0)
        assert abs(datetime.now(UTC) - at) < timedelta(minutes=5)
        assert request_id == "req-company-1"
    create, update, archive = rows
    assert create[4] is None
    assert create[5]["name"] == "Logged Co"
    assert create[5]["code"] == created["code"]
    assert update[4]["name"] == "Logged Co"
    assert update[5]["name"] == "Logged Co 2"
    assert archive[4]["status"] == 1
    assert archive[5]["status"] == 2


def test_failed_change_writes_no_log_row(api, world, migrated_db):
    a = world["a"]
    before = log_rows(migrated_db, a["tenant_id"], a["companies"][1])
    r = api.client.put(
        f"{COMPANIES}/{a['companies'][1]}",
        json={"name": "x", "code": f"{a['code']}-CO-00001"},
        headers=api.as_user(a, "admin"),
    )
    assert r.status_code == 409
    assert log_rows(migrated_db, a["tenant_id"], a["companies"][1]) == before


@pytest.mark.parametrize("statement", ["UPDATE {t} SET action = 'x'", "DELETE FROM {t}"])
def test_app_role_cannot_change_the_log(migrated_db, world, statement):
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(
            sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(world["a"]["tenant_id"]))
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(statement.format(t="platform.activity_log"))


def test_location_create_update_archive_are_logged(api, world, migrated_db):
    a = world["a"]
    h = api.as_user(a, "admin")
    url = "/api/platform/locations"
    body = {"name": "Logged Site", "companyId": a["companies"][0], "timeZone": "Asia/Kolkata"}
    created = api.client.post(url, json=body, headers=h).json()
    api.client.put(f"{url}/{created['id']}", json={**body, "name": "Logged Site 2"}, headers=h)
    api.client.post(f"{url}/{created['id']}/archive", headers=h)

    rows = log_rows(migrated_db, a["tenant_id"], created["id"])
    assert [r[0] for r in rows] == ["create", "update", "archive"]
    assert {r[1] for r in rows} == {a["users"]["admin"]["id"]}
    create, update, archive = rows
    assert create[4] is None
    assert create[5]["timeZone"] == "Asia/Kolkata"
    assert update[4]["name"] == "Logged Site"
    assert update[5]["name"] == "Logged Site 2"
    assert (archive[4]["status"], archive[5]["status"]) == (1, 2)
