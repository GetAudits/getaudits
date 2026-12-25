"""Which group audits include a checklist (028 T4; AC-028-02, 03)."""

from getaudits_shared.ids import new_id

from .test_audits_api import URL
from .test_people_groups_009 import add_group, admin, plain


def test_names_groups_counts_them_without_the_right_and_keeps_tenants_apart(api, tenant, in_tenant):
    first = plain(in_tenant, tenant, "Kitchen")["id"]
    second = plain(in_tenant, tenant, "Store")["id"]
    group = add_group(api, tenant, [first, second]).json()
    uses = f"{URL}/checklist-uses/{first}"
    got = api.client.get(uses, headers=admin(api, tenant)).json()
    item = {"id": group["id"], "name": "Opening checks", "note": "2 checklists together"}
    assert got == {"items": [item], "total": 1, "hidden": 0}
    without = api.client.get(uses, headers=api.as_user(tenant)).json()
    assert without == {"items": [], "total": 0, "hidden": 1}
    other = api.client.get(uses, headers=admin(api, new_id())).json()
    assert other == {"items": [], "total": 0, "hidden": 0}
