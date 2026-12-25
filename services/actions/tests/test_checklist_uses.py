"""Which rules say who gets the actions of a checklist (028 T4; AC-028-02, 03)."""

from getaudits_shared.ids import new_id

from .test_assignee_rules import ADA, create


def test_names_rules_counts_them_without_the_right_and_keeps_tenants_apart(api, tenant):
    h = api.as_user(tenant)
    checklist = new_id()
    rule = create(
        api, h, name="Kitchen", ruleType="checklist", locationIds=[], checklistIds=[checklist]
    )
    create(api, h, name="Elsewhere", assignees=[ADA])
    uses = f"/api/actions/checklist-uses/{checklist}"
    got = api.client.get(uses, headers=h).json()
    item = {"id": rule["id"], "name": "Kitchen", "note": "Actions go to 1 person"}
    assert got == {"items": [item], "total": 1, "hidden": 0}
    without = api.client.get(uses, headers=api.as_user(tenant, actions=[])).json()
    assert without == {"items": [], "total": 0, "hidden": 1}
    other = api.client.get(uses, headers=api.as_user(new_id())).json()
    assert other == {"items": [], "total": 0, "hidden": 0}
