"""Schedule import (004 T9; FR-004-26; AC-004-08; plan A12).

The remote parses the CSV and resolves codes, names and emails, then posts up to 500 rows. The
service checks every row and creates all of them or none, reporting each bad row.
"""

from getaudits_schedules.access import ALL_ACTIONS, CREATE

from .test_schedules_api import BASE, LONDON, body

URL = f"{BASE}/schedules/import"


def rows(n: int) -> list[dict]:
    return [body(locations=[LONDON], title=f"Imported {i + 1}") for i in range(n)]


def listed(api, headers) -> list[str]:
    res = api.client.get(f"{BASE}/schedules", params={"size": 100}, headers=headers)
    return [s["title"] for s in res.json()["items"]]


def test_good_rows_are_all_created(api, tenant):
    headers = api.as_user(tenant)
    res = api.client.post(URL, json={"rows": rows(3)}, headers=headers)
    assert res.status_code == 201, res.text
    out = res.json()
    assert out["created"] == 3
    assert len(out["ids"]) == 3
    assert listed(api, headers) == ["Imported 1", "Imported 2", "Imported 3"]
    log = api.client.get(f"{BASE}/schedules/{out['ids'][0]}/activity", headers=headers).json()
    assert [a["action"] for a in log["items"]] == ["import"]


def test_one_bad_row_creates_nothing(api, tenant):
    """AC-004-08: every bad row is reported with its row number; nothing is created."""
    headers = api.as_user(tenant)
    batch = rows(4)
    batch[1]["resolved"]["locations"][0]["timeZone"] = "Mars/Base"
    batch[3]["rule"] = {"kind": "once", "start": "2026-01-01"}
    res = api.client.post(URL, json={"rows": batch}, headers=headers)
    assert res.status_code == 422, res.text
    error = res.json()["error"]
    assert error["code"] == "import_failed"
    assert [(e["row"], e["code"]) for e in error["details"]["rows"]] == [
        (2, "invalid_time_zone"),
        (4, "no_occurrences"),
    ]
    assert listed(api, headers) == []


def test_badly_shaped_rows_and_limits(api, tenant):
    headers = api.as_user(tenant)
    shaped = rows(2)
    shaped[1]["durationMinutes"] = 5
    res = api.client.post(URL, json={"rows": shaped}, headers=headers)
    assert res.status_code == 422
    assert api.client.post(URL, json={"rows": []}, headers=headers).status_code == 422
    too_many = api.client.post(URL, json={"rows": rows(501)}, headers=headers)
    assert too_many.status_code == 422
    assert listed(api, headers) == []


def test_import_needs_create(api, tenant):
    no_create = api.as_user(tenant, actions=[a for a in ALL_ACTIONS if a != CREATE])
    assert api.client.post(URL, json={"rows": rows(1)}, headers=no_create).status_code == 403
