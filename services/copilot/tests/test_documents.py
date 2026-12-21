"""Files for Convert document (010 T6; FR-010-08; plan A8): the set rules, content checks, PDF
page count and Word text."""

import io
import zipfile
import zlib

import pytest
from getaudits_copilot import documents as d
from getaudits_shared.blobs import DOCX

JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def pdf(pages: int, *, packed: bool = False, encrypted: bool = False) -> bytes:
    """A small PDF with `pages` page objects, plain or inside a compressed object stream."""
    kids = " ".join(f"{3 + i} 0 R" for i in range(pages))
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {pages} >> endobj".encode(),
    ]
    page_objects = [
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>" for _ in range(pages)
    ]
    if packed:
        body = zlib.compress(b" ".join(page_objects))
        objects.append(
            b"9 0 obj << /Type /ObjStm /N %d /First 0 /Filter /FlateDecode /Length %d >>\nstream\n"
            % (pages, len(body))
            + body
            + b"\nendstream endobj"
        )
    else:
        objects += [f"{3 + i} 0 obj ".encode() + o + b" endobj" for i, o in enumerate(page_objects)]
    trailer = b"trailer << /Root 1 0 R" + (b" /Encrypt 8 0 R" if encrypted else b"") + b" >>"
    return b"%PDF-1.7\n" + b"\n".join(objects) + b"\n" + trailer + b"\n%%EOF"


def docx(body_xml: str) -> bytes:
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def para(text: str, style: str | None = None, page_break: bool = False) -> str:
    props = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    br = '<w:r><w:br w:type="page"/></w:r>' if page_break else ""
    return f"<w:p>{props}{br}<w:r><w:t>{text}</w:t></w:r></w:p>"


def spec(content_type: str, size: int = 1000, name: str = "file") -> d.FileSpec:
    return d.FileSpec(name=name, content_type=content_type, size=size)


# The set of files (FR-010-08)


@pytest.mark.parametrize(
    ("files", "kind"),
    [
        ([spec(d.PDF)], "pdf"),
        ([spec(DOCX)], "word"),
        ([spec(d.JPEG)], "photos"),
        ([spec(d.JPEG), spec(d.PNG)] * 2 + [spec(d.PNG)], "photos"),
    ],
)
def test_allowed_sets(files, kind):
    assert d.kind_of(files) == kind


@pytest.mark.parametrize(
    ("files", "code"),
    [
        ([], "unsupported_file"),
        ([spec("text/plain")], "unsupported_file"),
        ([spec("application/msword")], "unsupported_file"),
        ([spec(d.PDF), spec(d.PDF)], "too_many_files"),
        ([spec(d.PDF), spec(d.JPEG)], "too_many_files"),
        ([spec(d.JPEG)] * 6, "too_many_files"),
        ([spec(d.PDF, 20 * d.MB + 1)], "file_too_large"),
        ([spec(DOCX, 10 * d.MB + 1)], "file_too_large"),
        ([spec(d.PNG, 5 * d.MB + 1)], "file_too_large"),
        ([spec(d.PNG, 0)], "file_too_large"),
    ],
)
def test_refused_sets(files, code):
    with pytest.raises(d.DocumentError) as err:
        d.kind_of(files)
    assert err.value.code == code


def test_limits_are_the_spec_limits():
    assert d.kind_of([spec(d.PDF, 20 * d.MB)]) == "pdf"
    assert d.kind_of([spec(DOCX, 10 * d.MB)]) == "word"
    assert d.kind_of([spec(d.JPEG, 5 * d.MB)] * 5) == "photos"


# Content checked on the server


def test_content_must_match_the_declared_type():
    d.check_content(spec(d.JPEG), JPEG_BYTES)
    d.check_content(spec(d.PNG), PNG_BYTES)
    d.check_content(spec(d.PDF), pdf(1))
    d.check_content(spec(DOCX), docx(para("x")))
    for content_type, data in ((d.PDF, JPEG_BYTES), (d.JPEG, PNG_BYTES), (DOCX, pdf(1))):
        with pytest.raises(d.DocumentError) as err:
            d.check_content(spec(content_type), data)
        assert err.value.code == "unsupported_file"
    with pytest.raises(d.DocumentError):
        d.check_content(spec(d.PDF), b"")


def test_the_uploaded_size_is_checked_again():
    with pytest.raises(d.DocumentError) as err:
        d.check_content(spec(d.PNG), PNG_BYTES + b"\x00" * (5 * d.MB))
    assert err.value.code == "file_too_large"


# PDF pages


def test_pdf_pages_are_counted_plain_and_packed():
    assert d.pdf_pages(pdf(2)) == 2
    assert d.pdf_pages(pdf(7, packed=True)) == 7


def test_a_pdf_over_50_pages_is_refused():
    assert d.check_pdf(spec(d.PDF), pdf(50)) == 50
    with pytest.raises(d.DocumentError) as err:
        d.check_pdf(spec(d.PDF), pdf(51, packed=True))
    assert err.value.code == "too_many_pages"


def test_a_pdf_without_readable_pages_is_refused():
    for data in (pdf(2, encrypted=True), b"%PDF-1.7\n%%EOF"):
        with pytest.raises(d.DocumentError) as err:
            d.check_pdf(spec(d.PDF), data)
        assert err.value.code == "unreadable_file"


# Word text


def test_word_text_keeps_headings_order_pages_and_table_rows():
    body = (
        para("Kitchen checks", "Title")
        + para("Food storage", "Heading1")
        + para("Is raw meat below cooked food?")
        + "<w:tbl><w:tr>"
        + "<w:tc><w:p><w:r><w:t>Fridge below 5C?</w:t></w:r></w:p></w:tc>"
        + "<w:tc><w:p><w:r><w:t>Yes</w:t></w:r></w:p></w:tc>"
        + "</w:tr></w:tbl>"
        + para("Cleaning", "Heading1", page_break=True)
        + para("Are surfaces clean?")
    )
    assert d.word_text(docx(body)).splitlines() == [
        "Page 1",
        "# Kitchen checks",
        "# Food storage",
        "Is raw meat below cooked food?",
        "Fridge below 5C? | Yes",
        "Page 2",
        "# Cleaning",
        "Are surfaces clean?",
    ]


def test_word_rendered_page_breaks_are_used_when_saved():
    rendered = "<w:p><w:r><w:lastRenderedPageBreak/><w:t>Second page</w:t></w:r></w:p>"
    body = para("First page") + para("Still first", page_break=True) + rendered
    # Word saved where pages start, so the hard break is not counted twice.
    assert d.word_text(docx(body)).splitlines() == [
        "Page 1",
        "First page",
        "Still first",
        "Page 2",
        "Second page",
    ]


@pytest.mark.parametrize(
    "data",
    [
        docx(""),
        docx("<w:p/>"),
        b"PK\x03\x04 not a zip",
    ],
)
def test_word_files_without_text_are_refused(data):
    with pytest.raises(d.DocumentError):
        d.word_text(data)


def test_word_entities_are_refused():
    xml = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><w:document/>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    with pytest.raises(d.DocumentError) as err:
        d.word_text(buf.getvalue())
    assert err.value.code == "unreadable_file"


def test_a_word_file_that_unpacks_too_large_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"<a>" + b" " * (d.MAX_DOCUMENT_XML + 1) + b"</a>")
    with pytest.raises(d.DocumentError) as err:
        d.word_text(buf.getvalue())
    assert err.value.code == "file_too_large"


def test_codeant_431_text_before_a_page_break_stays_on_its_page():
    split = (
        '<w:p><w:r><w:t>End of page one.</w:t></w:r><w:r><w:br w:type="page"/></w:r>'
        "<w:r><w:t>Start of page two.</w:t></w:r></w:p>"
    )
    trailing = '<w:p><w:r><w:t>Last line of two</w:t></w:r><w:r><w:br w:type="page"/></w:r></w:p>'
    assert d.word_text(docx(split + trailing + para("On three"))).splitlines() == [
        "Page 1",
        "End of page one.",
        "Page 2",
        "Start of page two.",
        "Last line of two",
        "Page 3",
        "On three",
    ]


def test_codeant_431_a_break_inside_a_table_row_starts_the_page_after_it():
    row = (
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Exit clear?</w:t></w:r>"
        '<w:r><w:br w:type="page"/></w:r></w:p></w:tc>'
        "<w:tc><w:p><w:r><w:t>Yes</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )
    assert d.word_text(docx(row + para("Next"))).splitlines() == [
        "Page 1",
        "Exit clear? | Yes",
        "Page 2",
        "Next",
    ]


def test_codeant_431_malformed_word_xml_is_unreadable():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body><w:p></w:body>")
    with pytest.raises(d.DocumentError) as err:
        d.word_text(buf.getvalue())
    assert err.value.code == "unreadable_file"


def test_codeant_431_an_object_stream_too_large_to_unpack_is_unreadable(monkeypatch):
    monkeypatch.setattr(d, "MAX_UNPACKED", 64)
    data = pdf(3, packed=True)
    assert d.pdf_pages(data) == 0
    with pytest.raises(d.DocumentError) as err:
        d.check_pdf(spec("application/pdf", len(data)), data)
    assert err.value.code == "unreadable_file"


def _one_page_and_a_packed_stream() -> bytes:
    packed = pdf(3, packed=True)
    at = packed.index(b"9 0 obj")
    stream = packed[at : packed.index(b"endobj", at) + len(b"endobj")]
    return pdf(1).replace(b"trailer", stream + b"\ntrailer")


@pytest.mark.parametrize("damage", ["truncated", "corrupt"])
def test_codeant_432_a_damaged_object_stream_is_unreadable(damage):
    data = _one_page_and_a_packed_stream()
    assert d.pdf_pages(data) == 4
    start = data.index(b"stream\n") + len(b"stream\n")
    if damage == "truncated":
        data = data[: data.index(b"endstream")]
    else:
        data = data[:start] + b"not deflate data" + data[data.index(b"\nendstream") :]
    # One page is visible, but the rest cannot be counted: not accepted on a partial count.
    assert d.pdf_pages(data) == 0
