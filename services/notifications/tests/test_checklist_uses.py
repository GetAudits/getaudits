"""Which report emails follow a checklist (028 T4; AC-028-02, 03)."""

from getaudits_shared.ids import new_id

from .test_rules import BASE, body, headers

USES = "/api/notifications/checklist-uses/" + "c" * 32


def test_names_active_rules_counts_them_without_the_right_and_keeps_tenants_apart(api, tenant):
    h = headers(api, tenant)
    named = api.client.post(BASE, json=body(api, tenant), headers=h).json()
    api.client.post(BASE, json=body(api, tenant, name="All", checklistIds=[]), headers=h)
    api.client.post(BASE, json=body(api, tenant, name="Off", active=False), headers=h)
    api.client.post(BASE, json=body(api, tenant, name="Else", checklistIds=["d" * 32]), headers=h)
    got = api.client.get(USES, headers=h).json()
    assert [i["name"] for i in got["items"]] == ["All", "Fire safety to managers"]
    assert got["items"][1]["id"] == named["id"]
    assert got["items"][1]["note"] == "Email to 3 recipients"
    without = api.client.get(USES, headers=headers(api, tenant, distribution=())).json()
    assert without == {"items": [], "total": 0, "hidden": 2}
    other = api.client.get(USES, headers=headers(api, new_id())).json()
    assert other == {"items": [], "total": 0, "hidden": 0}
