"""Which workflows apply to a checklist (028 T4; AC-028-02, 03)."""

from getaudits_shared.ids import new_id

from .test_workflows_api import BASE, CHECKLIST, audit_workflow

USES = f"/api/workflows/checklist-uses/{CHECKLIST}"


def test_names_what_applies_and_nothing_of_another_tenant(api):
    tenant, other = new_id(), new_id()
    h = api.as_user(tenant)
    named = api.client.post(BASE, json=audit_workflow(), headers=h).json()
    everywhere = audit_workflow(name="Any checklist", checklistIds=[])
    api.client.post(BASE, json=everywhere, headers=h)
    api.client.post(BASE, json=audit_workflow(name="Else", checklistIds=["d2" * 16]), headers=h)
    old = api.client.post(BASE, json=audit_workflow(name="Old"), headers=h).json()
    api.client.post(f"{BASE}/{old['id']}/archive", headers=h)

    got = api.client.get(USES, headers=h).json()
    assert [i["name"] for i in got["items"]] == ["Any checklist", "Low scores"]
    assert got["items"][1] == {"id": named["id"], "name": "Low scores", "note": "Audits, 2 levels"}
    assert (got["total"], got["hidden"]) == (2, 0)
    empty = {"items": [], "total": 0, "hidden": 0}
    assert api.client.get(USES, headers=api.as_user(other)).json() == empty


def test_someone_without_access_gets_a_count_and_no_name(api):
    tenant = new_id()
    api.client.post(BASE, json=audit_workflow(), headers=api.as_user(tenant))
    got = api.client.get(USES, headers=api.as_user(tenant, workflows=())).json()
    assert got == {"items": [], "total": 0, "hidden": 1}
    assert api.client.get(USES[:-32] + "nope", headers=api.as_user(tenant)).status_code == 404
