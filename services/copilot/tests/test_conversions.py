"""010 T6: Convert document (FR-010-08, 09; AC-010-03; plan A5, A8).

Files are uploaded through the local blob store's signed forms, as the browser does with S3.
Every test uses the scripted model client: no test calls a real model.
"""

import base64
import io
import zipfile
from datetime import timedelta

import pytest
from getaudits_copilot import notice
from getaudits_copilot.model import ModelReply, json_reply
from getaudits_copilot.routes.conversions import CONVERT_SCHEMA
from getaudits_shared.blobs import DOCX
from getaudits_shared.ids import new_id

START = "/api/copilot/conversions"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PASS_FAIL = [
    {"label": "Pass", "colour": "green", "score": 100, "failed": False, "na": False},
    {"label": "Fail", "colour": "red", "score": 0, "failed": True, "na": False},
    {"label": "N/A", "colour": "grey", "score": None, "failed": False, "na": True},
]


def pdf(pages: int) -> bytes:
    kids = " ".join(f"{3 + i} 0 R" for i in range(pages))
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {pages} >> endobj".encode(),
    ] + [f"{3 + i} 0 obj << /Type /Page /Parent 2 0 R >> endobj".encode() for i in range(pages)]
    return b"%PDF-1.7\n" + b"\n".join(objects) + b"\ntrailer << /Root 1 0 R >>\n%%EOF"


def docx(*paragraphs: str) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def question(text: str) -> dict:
    return {
        "type": "single-choice",
        "text": text,
        "help": "",
        "required": True,
        "options": [dict(o) for o in PASS_FAIL],
        "unit": "",
    }


def converted(unreadable=None) -> dict:
    """What the model gives back for the two page kitchen checklist (AC-010-03)."""
    return {
        "name": "Kitchen opening checks",
        "description": "Checks before the kitchen opens.",
        "scoring": True,
        "pages": [
            {
                "title": "Page 1",
                "sections": [
                    {"title": "Food storage", "questions": [question("Is raw meat stored low?")]}
                ],
            },
            {
                "title": "Page 2",
                "sections": [{"title": "Cleaning", "questions": [question("Are boards clean?")]}],
            },
        ],
        "unreadable": unreadable
        if unreadable is not None
        else [{"page": 2, "text": "Hand wash sink has ... (smudged)"}],
    }


def ai_on(api) -> str:
    tenant = new_id()
    r = api.client.put(
        "/api/copilot/ai-settings",
        json={"enabled": True, "noticeVersion": notice.VERSION},
        headers=api.as_user(tenant, ai_settings=("view", "edit")),
    )
    assert r.status_code == 200
    return tenant


@pytest.fixture
def script(model):
    model.requests.clear()
    model.replies.clear()
    yield model.replies
    model.replies.clear()


def start(api, headers, *files: tuple[str, str, bytes]):
    body = {"files": [{"fileName": n, "contentType": t, "size": len(d)} for n, t, d in files]}
    return api.client.post(START, json=body, headers=headers)


def upload(api, form: dict, data: bytes, content_type: str) -> None:
    r = api.client.post(
        form["upload"]["url"],
        data=form["upload"]["fields"],
        files={"file": ("f", data, content_type)},
    )
    assert r.status_code == 204, r.text


def uploaded(api, headers, *files: tuple[str, str, bytes]) -> dict:
    r = start(api, headers, *files)
    assert r.status_code == 201, r.text
    out = r.json()
    for form, (_, content_type, data) in zip(out["uploads"], files, strict=True):
        upload(api, form, data, content_type)
    return out


def convert(api, headers, cid: str, **body):
    return api.client.post(f"{START}/{cid}/draft", json=body, headers=headers)


def row(stack, migrated_db, cid: str) -> dict:
    with migrated_db.admin() as conn:
        found = conn.execute(
            "SELECT status, files, created_at, expires_at, finished_at, files_deleted_at"
            " FROM copilot.conversions WHERE id = %s",
            (cid,),
        ).fetchone()
    keys = ("status", "files", "created_at", "expires_at", "finished_at", "files_deleted_at")
    return dict(zip(keys, found, strict=True))


def test_ac_010_03_a_two_page_pdf_becomes_a_draft_and_its_file_is_deleted(
    stack, migrated_db, model, script
):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    data = pdf(2)
    started = uploaded(api, author, ("kitchen.pdf", "application/pdf", data))
    assert started["kind"] == "pdf"
    [form] = started["uploads"]
    assert form["key"] == f"uploads/{tenant}/{started['id']}/1"
    assert stack["blobs"].get(form["key"]) == data
    script.append(json_reply(converted(), tokens=(5000, 900)))
    r = convert(api, author, started["id"], scoring="pass_fail")
    assert r.status_code == 200, r.text
    body = r.json()
    # The draft keeps the document's sections and wording; unreadable items keep their page.
    sections = [s["title"] for p in body["content"]["pages"] for s in p["sections"]]
    assert sections == ["Food storage", "Cleaning"]
    assert body["questionCount"] == 2
    assert body["unreadable"] == [{"page": 2, "text": "Hand wash sink has ... (smudged)"}]
    assert body["label"] == "AI draft. Check it before you rely on it."
    # The PDF went inline, with the conversion rules and the schema with unreadable items.
    [sent] = model.requests
    assert sent.schema == CONVERT_SCHEMA and sent.effort == "medium"
    document, ask = sent.messages[0]["content"]
    assert document["type"] == "document"
    assert base64.b64decode(document["source"]["data"]) == data
    assert "Convert this document" in ask["text"]
    assert "unreadable" in sent.system
    # The file is gone at once, and the record says when; it would have expired in 24 hours.
    assert stack["blobs"].get(form["key"]) is None
    record = row(stack, migrated_db, started["id"])
    assert record["status"] == "converted"
    assert record["expires_at"] - record["created_at"] == timedelta(hours=24)
    assert record["files_deleted_at"] is not None
    assert record["files"][0]["name"] == "kitchen.pdf"
    # Converted once only.
    again = convert(api, author, started["id"])
    assert again.status_code == 409 and again.json()["error"]["code"] == "conversion_finished"


def test_a_word_file_is_sent_as_its_text(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = uploaded(api, author, ("checks.docx", DOCX, docx("Food storage", "Is meat low?")))
    script.append(json_reply(converted(unreadable=[])))
    r = convert(api, author, started["id"])
    assert r.status_code == 200, r.text
    assert r.json()["unreadable"] == []
    [sent] = model.requests
    text = sent.messages[0]["content"][0]["text"]
    assert "<document>\nPage 1\nFood storage\nIs meat low?\n</document>" in text


def test_photos_are_numbered_and_pages_beyond_them_are_dropped(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    files = [("1.jpg", "image/jpeg", JPEG), ("2.png", "image/png", PNG)]
    started = uploaded(api, author, *files)
    assert started["kind"] == "photos"
    items = [{"page": 2, "text": "Torn corner"}, {"page": 9, "text": "Faded line"}]
    script.append(json_reply(converted(unreadable=items)))
    r = convert(api, author, started["id"])
    assert r.status_code == 200, r.text
    assert r.json()["unreadable"] == [
        {"page": 2, "text": "Torn corner"},
        {"page": None, "text": "Faded line"},
    ]
    [sent] = model.requests
    kinds = [(b["type"], b.get("text")) for b in sent.messages[0]["content"][:4]]
    assert kinds == [("text", "Photo 1"), ("image", None), ("text", "Photo 2"), ("image", None)]


@pytest.mark.parametrize(
    ("files", "code"),
    [
        ([("a.txt", "text/plain", b"hello")], "unsupported_file"),
        (
            [("a.pdf", "application/pdf", b"x" * 10), ("b.pdf", "application/pdf", b"x")],
            "too_many_files",
        ),
        ([("p.png", "image/png", PNG)] * 6, "validation_error"),
    ],
)
def test_files_are_checked_before_upload(stack, script, files, code):
    api = stack["api"]
    tenant = ai_on(api)
    r = start(api, api.as_user(tenant), *files)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_a_file_over_its_limit_is_refused_before_upload(stack):
    api = stack["api"]
    tenant = ai_on(api)
    body = {
        "files": [
            {"fileName": "big.pdf", "contentType": "application/pdf", "size": 20 * 1024 * 1024 + 1}
        ]
    }
    r = api.client.post(START, json=body, headers=api.as_user(tenant))
    assert r.status_code == 422 and r.json()["error"]["code"] == "file_too_large"


def test_content_that_is_not_its_type_is_refused_and_deleted(stack, migrated_db, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = start(api, author, ("fake.pdf", "application/pdf", PNG)).json()
    # The form pins the type; the bytes are a PNG all the same.
    upload(api, started["uploads"][0], PNG, "application/pdf")
    r = convert(api, author, started["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_file"
    assert stack["blobs"].get(started["uploads"][0]["key"]) is None
    assert row(stack, migrated_db, started["id"])["status"] == "failed"
    assert script == []  # nothing was sent to the model


def test_a_pdf_over_50_pages_is_refused_on_the_server(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = uploaded(api, author, ("long.pdf", "application/pdf", pdf(51)))
    r = convert(api, author, started["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "too_many_pages"


def test_a_missing_upload_can_be_sent_and_converted_later(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    data = pdf(1)
    started = start(api, author, ("late.pdf", "application/pdf", data)).json()
    r = convert(api, author, started["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "upload_missing"
    upload(api, started["uploads"][0], data, "application/pdf")
    script.append(json_reply(converted(unreadable=[])))
    assert convert(api, author, started["id"]).status_code == 200


def test_an_expired_conversion_is_refused(stack, migrated_db, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = uploaded(api, author, ("old.pdf", "application/pdf", pdf(1)))
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE copilot.conversions SET created_at = created_at - interval '2 days',"
            " expires_at = expires_at - interval '2 days' WHERE id = %s",
            (started["id"],),
        )
    r = convert(api, author, started["id"])
    assert r.status_code == 410 and r.json()["error"]["code"] == "conversion_expired"


def test_a_declined_or_failed_conversion_deletes_the_file(stack, migrated_db, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = uploaded(api, author, ("k.pdf", "application/pdf", pdf(1)))
    script.append(ModelReply([], "refusal", 30, 0))
    r = convert(api, author, started["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_refused"
    assert stack["blobs"].get(started["uploads"][0]["key"]) is None
    assert row(stack, migrated_db, started["id"])["status"] == "failed"


def test_unreadable_items_follow_the_wording_rules(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = uploaded(api, author, ("k.pdf", "application/pdf", pdf(1)))
    bad = converted(unreadable=[{"page": 1, "text": "Site is fully compliant"}])
    script += [json_reply(bad), json_reply(converted(unreadable=[]))]
    r = convert(api, author, started["id"])
    assert r.status_code == 200, r.text


def test_conversions_need_ai_on_create_access_and_the_same_person(stack, script):
    api = stack["api"]
    pdf_file = ("k.pdf", "application/pdf", pdf(1))
    off = start(api, api.as_user(new_id()), pdf_file)
    assert off.status_code == 403 and off.json()["error"]["code"] == "ai_disabled"
    tenant = ai_on(api)
    reader = api.as_user(tenant, checklists=("view",))
    assert start(api, reader, pdf_file).status_code == 403
    started = uploaded(api, api.as_user(tenant), pdf_file)
    other = api.as_user(tenant, user_id="2" * 32)
    assert convert(api, other, started["id"]).status_code == 404
    elsewhere = api.as_user(new_id())
    assert convert(api, elsewhere, started["id"]).status_code in (403, 404)
    assert convert(api, api.as_user(tenant), "not-an-id").status_code == 422
    assert script == []


def test_an_unreachable_model_keeps_the_files_for_another_try(stack, migrated_db, script):
    api = stack["api"]
    tenant = ai_on(api)
    author = api.as_user(tenant)
    started = uploaded(api, author, ("k.pdf", "application/pdf", pdf(1)))
    r = convert(api, author, started["id"])  # nothing scripted
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_unavailable"
    assert stack["blobs"].get(started["uploads"][0]["key"]) is not None
    assert row(stack, migrated_db, started["id"])["status"] == "waiting"
    script.append(json_reply(converted(unreadable=[])))
    assert convert(api, author, started["id"]).status_code == 200
