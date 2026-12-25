"""Which schedules start a checklist (028 T4; AC-028-02, 03)."""

from getaudits_shared.ids import new_id

from .test_schedules_api import BASE, SAFETY, create


def test_names_schedules_in_reach_counts_the_rest_and_keeps_tenants_apart(api, tenant):
    created = create(api, tenant).json()
    uses = f"{BASE}/checklist-uses/{SAFETY}"
    h = api.as_user(tenant)
    got = api.client.get(uses, headers=h).json()
    assert [(i["id"], i["name"]) for i in got["items"]] == [(created["id"], created["title"])]
    assert (got["total"], got["hidden"]) == (1, 0)
    assert got["items"][0]["note"].endswith(("location", "locations"))

    empty = {"items": [], "total": 0, "hidden": 0}
    assert api.client.get(uses, headers=api.as_user("f" * 32)).json() == empty
    assert api.client.get(f"{BASE}/checklist-uses/{new_id()}", headers=h).json() == empty
    without = api.client.get(uses, headers=api.as_user(tenant, actions=[])).json()
    assert without == {"items": [], "total": 0, "hidden": 1}

    api.client.post(f"{BASE}/schedules/{created['id']}/archive", headers=h)
    assert api.client.get(uses, headers=h).json() == empty
