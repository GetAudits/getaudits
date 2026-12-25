"""Uploaded files are looked into before they are kept (026 T3; AC-026-08, 09)."""

import io
import zipfile
import zlib

import pytest
from getaudits_shared.blobs import CSV, DOC, DOCX, XLSX, LocalBlobStore
from getaudits_shared.filecheck import TEST_FILE, refusal, stored_refusal

PDF = "application/pdf"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
TYPES = b"<Types><Override PartName='/word/document.xml'/></Types>"


def pdf(body: bytes = b"") -> bytes:
    return b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog " + body + b" >>\nendobj\n%%EOF"


def packed_pdf(content: bytes, head: bytes = b"/Filter /FlateDecode") -> bytes:
    return (
        b"%PDF-1.7\n4 0 obj\n<< /Type /ObjStm /N 1 "
        + head
        + b" >>\nstream\r\n"
        + zlib.compress(content)
        + b"\nendstream\nendobj\n%%EOF"
    )


def office(parts: dict[str, bytes], main: str = "word/document.xml") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in {"[Content_Types].xml": TYPES, main: b"<w/>", **parts}.items():
            z.writestr(name, data)
    return out.getvalue()


def rel(kind: str, target: str, mode: str = "External") -> bytes:
    return f'<Relationships><Relationship Type="x/{kind}" Target="{target}" TargetMode="{mode}"/>\
</Relationships>'.encode()


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        (PDF, pdf(b"/OpenAction [3 0 R /Fit]")),
        (PDF, packed_pdf(b"1 0 << /Type /Page >>")),
        ("image/jpeg", JPEG),
        ("image/jpeg", JPEG + b"ftypmp42 a phone's moving photo"),
        ("image/jpeg", JPEG + b"PK\x05\x06 not really an archive"),
        (DOCX, office({"word/_rels/document.xml.rels": rel("hyperlink", "https://example.com")})),
        (DOCX, office({"word/embeddings/chart1.xlsx": b"a chart's numbers"})),
        (XLSX, office({}, "xl/workbook.xml")),
        (DOC, OLE),
        (CSV, "name,score\nCafé,90\n".encode()),
        (CSV, b"a" * 40 + "Café".encode("latin-1")),
    ],
)
def test_ordinary_files_are_kept(content_type, data):
    assert refusal(content_type, data) is None


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        (PDF, pdf(b"/OpenAction << /S /JavaScript /JS (app.alert(1)) >>")),
        (PDF, pdf(b"/OpenAction << /S /J#61vaScript >>")),
        (PDF, pdf(b"/AA << /O << /S /Launch /F (cmd.exe) >> >>")),
        (PDF, pdf(b"/Names << /EmbeddedFiles 3 0 R >>")),
        (PDF, packed_pdf(b"1 0 << /S /JavaScript >>")),
        (PDF, packed_pdf(b"1 0 << >>", b"/Filter /LZWDecode")),
        (PDF, packed_pdf(b"x") + b"trailer << /Encrypt 9 0 R >>"),
        (PDF, packed_pdf(b"x").replace(b"stream\r\n", b"stream\r\nzz", 1)),
        (PDF, pdf(TEST_FILE)),
        ("image/jpeg", JPEG + office({})),
        (DOCX, office({"word/vbaProject.bin": b"macro"})),
        (DOCX, office({"word/activeX/activeX1.xml": b"<x/>"})),
        (DOCX, office({"word/embeddings/oleObject1.bin": b"MZ"})),
        (
            DOCX,
            office({"word/_rels/settings.xml.rels": rel("attachedTemplate", "https://x.example")}),
        ),
        (DOCX, office({})[:-30]),
        (DOC, OLE + "_VBA_PROJECT".encode("utf-16-le")),
        (DOC, OLE + "\x01Ole10Native".encode("utf-16-le")),
    ],
)
def test_files_that_carry_a_program_are_refused(content_type, data):
    found = refusal(content_type, data)
    assert found is not None
    assert found.code == "unsafe_file"
    assert found.message.startswith("This file was not kept: ")


def test_an_archive_that_grows_too_much_is_refused(monkeypatch):
    monkeypatch.setattr("getaudits_shared.filecheck.MAX_UNPACKED", 1000)
    assert refusal(DOCX, office({"word/media/a.png": b"0" * 5000})).code == "unsafe_file"
    assert refusal(PDF, packed_pdf(b"0" * 5000)).code == "unsafe_file"


def test_the_wrong_type_is_refused_as_before():
    assert refusal(PDF, JPEG).code == "unsupported_file"
    assert refusal(DOCX, office({}, "xl/workbook.xml")).code == "unsupported_file"
    assert refusal(CSV, b"a,b\n" * 20 + b"\x00").code == "unsupported_file"
    assert refusal("image/png", b"MZ" + b"\x00" * 64).code == "unsupported_file"


def test_a_stored_file_is_read_whole(tmp_path):
    store = LocalBlobStore(tmp_path, b"k", prefix="/api/x")
    store.write("t/1", pdf(b"/S /JavaScript"))
    store.write("t/2", pdf())
    assert stored_refusal(store, "t/1", PDF).code == "unsafe_file"
    assert stored_refusal(store, "t/2", PDF) is None
    assert stored_refusal(store, "t/none", PDF) is None
