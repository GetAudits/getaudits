"""The audit run reads a question's reference picture through forms (019 T3; FR-019-04;
BR-019-03; plan A4)."""

from getaudits_audits.access import VIEW
from getaudits_shared.ids import new_id

from .conftest import FORMS
from .helpers import checklist, content
from .test_audits_api import URL, started


def picture_checklist(in_tenant, tenant, key):
    doc, _ = content()
    question = doc["pages"][0]["sections"][0]["questions"][0]
    question["picture"] = {"key": key, "name": "Sink.png", "contentType": "image/png"}
    return checklist(in_tenant, tenant, doc=doc), question["id"]


def test_the_run_gets_a_short_lived_link_for_the_question_picture(api, tenant, in_tenant):
    key = f"{tenant}/question-pictures/{new_id()}/{new_id()}"
    cl, qid = picture_checklist(in_tenant, tenant, key)
    FORMS.pictures[(tenant, key)] = "https://files.example.test/sink.png?signed"
    audit = started(api, tenant, cl)
    r = api.client.get(
        f"{URL}/audits/{audit['id']}/questions/{qid}/picture",
        headers=api.as_user(tenant, actions=(VIEW,)),
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"url": "https://files.example.test/sink.png?signed"}
    assert FORMS.calls[-1] == (tenant, {"key": key})


def test_no_picture_unknown_question_or_other_tenant_is_not_found(api, tenant, in_tenant):
    key = f"{tenant}/question-pictures/{new_id()}/{new_id()}"
    cl, qid = picture_checklist(in_tenant, tenant, key)
    audit = started(api, tenant, cl)
    h = api.as_user(tenant)
    base = f"{URL}/audits/{audit['id']}/questions"
    assert api.client.get(f"{base}/{qid}/picture", headers=h).status_code == 404  # file gone
    assert api.client.get(f"{base}/{new_id()}/picture", headers=h).status_code == 404
    other = api.as_user(new_id())
    assert api.client.get(f"{base}/{qid}/picture", headers=other).status_code == 404
