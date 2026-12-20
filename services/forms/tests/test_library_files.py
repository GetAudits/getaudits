"""Feature 008 T1 (FR-008-09, 15, 16, AC-008-08): the template library files.

Every file parses as a template, passes the 003 publish rules, has a scored question, keeps the
wording rules, and its sample answers fit its questions and fail 1 to 3 of them. An invalid file
fails the load, and with it the service start.
"""

import json
from pathlib import Path

import pytest
from getaudits_forms.app import create_app
from getaudits_forms.library_files import (
    INDUSTRIES,
    LIBRARY_ROOT,
    LibraryError,
    load_library,
)

QID = "a" * 32
YES, NO, NA = "b" * 32, "c" * 32, "d" * 32


def template(**over) -> dict:
    question = {
        "id": QID,
        "type": "single-choice",
        "text": "Is the floor clear of trip hazards?",
        "options": [
            {"id": YES, "label": "Yes", "colour": "green", "score": 1},
            {"id": NO, "label": "No", "colour": "red", "score": 0, "failed": True},
            {"id": NA, "label": "N/A", "na": True},
        ],
    }
    body = {
        "id": "floor-walk",
        "industry": "retail",
        "name": "Floor walk",
        "description": "A short walk of the shop floor.",
        "version": 1,
        "standardNamed": False,
        "content": {
            "scoring": True,
            "kind": "audit",
            "pages": [
                {
                    "id": "e" * 32,
                    "title": "Shop floor",
                    "sections": [{"id": "f" * 32, "title": "Floor", "questions": [question]}],
                }
            ],
        },
        "sampleAnswers": {QID: [NO]},
    }
    body.update(over)
    return body


def write(root: Path, body: dict, industry: str | None = None, name: str | None = None) -> Path:
    folder = root / (industry or body["industry"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name or body['id']}.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def codes(root: Path) -> set[str]:
    with pytest.raises(LibraryError) as caught:
        load_library(root)
    return {p.code for p in caught.value.problems}


def test_the_shipped_library_loads_with_every_industry() -> None:
    library = load_library(LIBRARY_ROOT)
    assert len(INDUSTRIES) == 21
    assert set(library.by_industry) == set(INDUSTRIES)
    assert all(library.by_industry[i] for i in INDUSTRIES)
    for t in library.templates:
        assert 10 <= t.question_count <= 40, t.id


def test_a_valid_file_loads(tmp_path: Path) -> None:
    write(tmp_path, template())
    library = load_library(tmp_path)
    assert [t.id for t in library.templates] == ["floor-walk"]
    assert library.get("floor-walk").failed_in_sample == 1


def test_a_file_that_is_not_json_is_refused(tmp_path: Path) -> None:
    (tmp_path / "retail").mkdir()
    (tmp_path / "retail" / "broken.json").write_text("{", encoding="utf-8")
    assert codes(tmp_path) == {"not_json"}


def test_a_file_that_does_not_fit_the_schema_is_refused(tmp_path: Path) -> None:
    write(tmp_path, template(version=0))
    assert codes(tmp_path) == {"bad_file"}


@pytest.mark.parametrize(
    ("industry", "name"),
    [("warehouses", None), (None, "other-name")],
    ids=["folder", "file name"],
)
def test_the_folder_and_file_name_must_match(tmp_path: Path, industry, name) -> None:
    write(tmp_path, template(), industry=industry, name=name)
    assert "misplaced" in codes(tmp_path)


def test_an_unknown_industry_is_refused(tmp_path: Path) -> None:
    write(tmp_path, template(industry="space-travel"))
    assert "bad_file" in codes(tmp_path)


def test_two_templates_cannot_share_an_id(tmp_path: Path) -> None:
    write(tmp_path, template())
    write(tmp_path, template(industry="warehouses"))
    assert "duplicate_template" in codes(tmp_path)


def test_the_publish_rules_apply(tmp_path: Path) -> None:
    body = template()
    body["content"]["pages"][0]["sections"][0]["questions"][0]["text"] = ""
    write(tmp_path, body)
    assert "empty_text" in codes(tmp_path)


def test_a_template_needs_a_scored_question(tmp_path: Path) -> None:
    body = template()
    body["content"]["scoring"] = False
    write(tmp_path, body)
    assert "no_scored_question" in codes(tmp_path)


@pytest.mark.parametrize(
    "text",
    [
        "Is the site compliant?",
        "Confirms compliance with the law",
        "Certified safe",
        "Accredited kitchen",
        "Guaranteed to pass",
    ],
)
def test_no_compliance_claims(tmp_path: Path, text: str) -> None:
    write(tmp_path, template(description=text))
    assert "claim_word" in codes(tmp_path)


def test_no_em_dash(tmp_path: Path) -> None:
    write(tmp_path, template(name="Floor walk \u2014 daily"))
    assert "em_dash" in codes(tmp_path)


def test_sample_answers_must_fail_one_to_three_questions(tmp_path: Path) -> None:
    write(tmp_path, template(sampleAnswers={QID: [YES]}))
    assert "sample_fails" in codes(tmp_path)


def test_sample_answers_must_fit_their_questions(tmp_path: Path) -> None:
    write(tmp_path, template(sampleAnswers={QID: [NO], "9" * 32: [NO]}))
    assert "sample_unknown_question" in codes(tmp_path)
    (tmp_path / "retail" / "floor-walk.json").unlink()
    write(tmp_path, template(sampleAnswers={QID: ["0" * 32]}))
    assert "sample_bad_answer" in codes(tmp_path)


def test_an_invalid_library_stops_the_service_start(tmp_path: Path) -> None:
    write(tmp_path, template(description="Certified safe"))
    with pytest.raises(LibraryError):
        create_app(library_root=tmp_path)


# CodeAnt review, PR #373.
def test_an_na_option_does_not_make_a_question_scored(tmp_path: Path) -> None:
    body = template()
    options = body["content"]["pages"][0]["sections"][0]["questions"][0]["options"]
    for option in options:
        option["score"] = 0
    options[2]["score"] = 1  # the N/A option
    write(tmp_path, body)
    assert "no_scored_question" in codes(tmp_path)


@pytest.mark.parametrize(
    "where", ["stray.json", "retail/deeper/floor-walk.json", "retail/notes.txt"]
)
def test_every_file_under_the_root_is_accounted_for(tmp_path: Path, where: str) -> None:
    write(tmp_path, template())
    path = tmp_path / where
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}", encoding="utf-8")
    assert "stray_file" in codes(tmp_path)


def test_the_template_id_follows_the_wording_rules(tmp_path: Path) -> None:
    other = "g" + "oaudit"
    write(tmp_path, template(id=f"{other}-floor-walk"))
    assert "other_product" in codes(tmp_path)


def test_the_app_serves_the_library_it_checked(tmp_path: Path, api, migrated_db, tenant) -> None:
    import asyncio

    from fastapi.testclient import TestClient
    from getaudits_forms.access import VIEW
    from getaudits_forms.app import API_PREFIX
    from getaudits_shared.access_grant import GrantVerifier, jwks_of
    from getaudits_shared.auth import TokenVerifier
    from getaudits_shared.db import make_pool

    write(tmp_path, template())
    issuer, signer = api.issuer, api.signer
    app = create_app(
        token_verifier=TokenVerifier(
            issuer.issuer, issuer.client_id, issuer.jwks_url, jwks_fetcher=issuer.jwks
        ),
        grant_verifier=GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(signer)),
        pool=make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=1),
        library_root=tmp_path,
    )
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        r = client.get(
            f"{API_PREFIX}/library/templates", headers=api.as_user(tenant, actions=[VIEW])
        )
    assert r.status_code == 200, r.text
    assert [t["id"] for t in r.json()["items"]] == ["floor-walk"]
