"""Feature 008 T2 (FR-008-10 to 13, AC-008-03, 04): the template library API.

List and search the shipped templates, open one with its sample answers, see its sample report
scored with the 003 and 005 rules, and use it to make a draft checklist with new ids that keeps
a record of the template and version it came from.
"""

from getaudits_forms.access import CREATE, VIEW
from getaudits_forms.app import API_PREFIX
from getaudits_forms.library_files import INDUSTRIES, library
from getaudits_shared.checklist import Content, failed_questions, percentage, score, walk

URL = f"{API_PREFIX}/library"
TEMPLATE = "warehouse-racking-inspection"


def test_the_list_is_paged_and_shows_each_card(api, tenant) -> None:
    r = api.client.get(f"{URL}/templates?size=5", headers=api.as_user(tenant, actions=[VIEW]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == len(library().templates)
    assert len(body["items"]) == 5
    card = body["items"][0]
    assert set(card) >= {
        "id",
        "industry",
        "industryLabel",
        "name",
        "description",
        "questionCount",
        "sectionCount",
        "standardNamed",
        "version",
    }
    assert card["industry"] == next(iter(INDUSTRIES))


def test_every_card_says_what_its_sections_cover(api, tenant) -> None:
    """008 T14 (FR-008-10): the sections in order, adding up to the card's counts."""
    headers = api.as_user(tenant, actions=[VIEW])
    cards: list[dict] = []
    for page in (1, 2):
        r = api.client.get(f"{URL}/templates?size=100&page={page}", headers=headers)
        cards += r.json()["items"]
    assert len(cards) == len(library().templates)
    for card in cards:
        content = library().get(card["id"]).file.content
        shipped = [s for page in content.pages for s in page.sections]
        placed = [s.id for s in shipped for group in [s, *s.subsections] for _ in group.questions]
        assert [(s["id"], s["title"], s["questionCount"]) for s in card["sections"]] == [
            (s.id, s.title, placed.count(s.id)) for s in shipped
        ]
        assert card["sectionCount"] == len(shipped)
        assert card["questionCount"] == len(placed)


def test_search_matches_name_description_and_industry(api, tenant) -> None:
    headers = api.as_user(tenant, actions=[VIEW])
    by_name = api.client.get(f"{URL}/templates?search=racking", headers=headers).json()
    assert [t["id"] for t in by_name["items"]] == [TEMPLATE]
    by_text = api.client.get(f"{URL}/templates?search=walkround", headers=headers).json()
    assert {t["id"] for t in by_text["items"]} >= {"care-home-daily-walkround"}
    by_industry = api.client.get(f"{URL}/templates?search=care%20homes", headers=headers).json()
    assert {t["industry"] for t in by_industry["items"]} == {"care-homes"}
    filtered = api.client.get(f"{URL}/templates?industry=warehouses", headers=headers).json()
    assert {t["industry"] for t in filtered["items"]} == {"warehouses"}


def test_industries_are_listed_with_counts(api, tenant) -> None:
    r = api.client.get(f"{URL}/industries", headers=api.as_user(tenant, actions=[VIEW]))
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [i["id"] for i in rows] == list(INDUSTRIES)
    assert all(i["count"] == len(library().by_industry[i["id"]]) for i in rows)


def test_the_library_needs_forms_access(api, tenant) -> None:
    r = api.client.get(f"{URL}/templates", headers=api.as_user(tenant, actions=[]))
    assert r.status_code == 403


def test_a_template_opens_with_its_content_and_sample_answers(api, tenant) -> None:
    r = api.client.get(f"{URL}/templates/{TEMPLATE}", headers=api.as_user(tenant, actions=[VIEW]))
    assert r.status_code == 200, r.text
    body = r.json()
    shipped = library().get(TEMPLATE).file
    assert body["content"] == shipped.content.model_dump(mode="json", by_alias=True)
    assert body["sampleAnswers"] == shipped.sample_answers
    assert (
        api.client.get(
            f"{URL}/templates/no-such-template", headers=api.as_user(tenant, actions=[VIEW])
        ).status_code
        == 404
    )


def test_the_sample_report_matches_the_scoring_rules(api, tenant) -> None:
    """AC-008-03: section scores add up to `checklist.score` of the sample answers."""
    r = api.client.get(
        f"{URL}/templates/{TEMPLATE}/sample-report", headers=api.as_user(tenant, actions=[VIEW])
    )
    assert r.status_code == 200, r.text
    report = r.json()
    shipped = library().get(TEMPLATE).file
    total, maximum = score(shipped.content, shipped.sample_answers)
    assert (report["score"], report["maxScore"]) == (total, maximum)
    assert report["percentage"] == percentage(total, maximum)
    assert sum(s["score"] for s in report["sections"]) == total
    assert sum(s["maxScore"] for s in report["sections"]) == maximum
    assert [s["title"] for s in report["sections"]] == [
        s.title for p in shipped.content.pages for s in p.sections
    ]
    failed = failed_questions(shipped.content, shipped.sample_answers)
    assert [f["questionId"] for f in report["failed"]] == failed
    assert all(f["answer"] and f["questionText"] and f["sectionTitle"] for f in report["failed"])


def test_use_template_makes_a_draft_with_new_ids_and_its_source(api, tenant, migrated_db) -> None:
    """AC-008-04: new ids everywhere, the source recorded, the library unchanged."""
    headers = api.as_user(tenant)
    before = library().get(TEMPLATE).file.model_dump(mode="json", by_alias=True)
    r = api.client.post(
        f"{URL}/templates/{TEMPLATE}/use",
        json={"name": "Racking, north warehouse", "tagIds": [], "departmentIds": []},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["name"] == "Racking, north warehouse"
    assert made["status"] == "draft"
    assert made["sourceTemplateId"] == TEMPLATE
    assert made["sourceTemplateVersion"] == 1

    draft = api.client.get(f"{API_PREFIX}/checklists/{made['id']}/draft", headers=headers).json()
    copy = Content.model_validate(draft["content"])
    shipped = library().get(TEMPLATE).file.content
    assert [p.question.text for p in walk(copy)] == [p.question.text for p in walk(shipped)]

    def ids(content: Content) -> set[str]:
        out = set()
        for page in content.pages:
            out.add(page.id)
            for s in page.sections:
                out.add(s.id)
                for q in s.questions:
                    out.add(q.id)
                    out.update(o.id for o in getattr(q, "options", []))
        return out

    assert not ids(copy) & ids(shipped)
    assert library().get(TEMPLATE).file.model_dump(mode="json", by_alias=True) == before
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT action, after FROM forms.activity_log WHERE tenant_id = %s AND entity_id = %s",
            (tenant, made["id"]),
        ).fetchone()
    assert row[0] == "create_from_template"
    assert row[1]["source_template_id"] == TEMPLATE


def test_use_template_remaps_conditions_to_the_new_ids(api, tenant) -> None:
    """A condition in the copy points at the copied question and option, never the template's."""
    from getaudits_forms.routes.templates import remap_ids

    shipped = library().get(TEMPLATE).file.content.model_dump(mode="json", by_alias=True)
    section = shipped["pages"][0]["sections"][0]
    first, second = section["questions"][0], section["questions"][1]
    second["condition"] = {"questionId": first["id"], "anyOf": [first["options"][1]["id"]]}
    copy = remap_ids(Content.model_validate(shipped)).model_dump(mode="json", by_alias=True)
    copied = copy["pages"][0]["sections"][0]["questions"]
    assert copied[1]["condition"]["questionId"] == copied[0]["id"] != first["id"]
    assert copied[1]["condition"]["anyOf"] == [copied[0]["options"][1]["id"]]


def test_use_template_needs_create_access_and_a_free_name(api, tenant) -> None:
    body = {"name": "Racking check", "tagIds": [], "departmentIds": []}
    viewer = api.as_user(tenant, actions=[VIEW])
    assert (
        api.client.post(f"{URL}/templates/{TEMPLATE}/use", json=body, headers=viewer).status_code
        == 403
    )
    creator = api.as_user(tenant, actions=[VIEW, CREATE])
    first = api.client.post(f"{URL}/templates/{TEMPLATE}/use", json=body, headers=creator)
    assert first.status_code == 201, first.text
    again = api.client.post(f"{URL}/templates/{TEMPLATE}/use", json=body, headers=creator)
    assert again.status_code == 409
    renamed = {**body, "name": "Racking check 2"}
    used_twice = api.client.post(f"{URL}/templates/{TEMPLATE}/use", json=renamed, headers=creator)
    assert used_twice.status_code == 201
    assert used_twice.json()["id"] != first.json()["id"]
