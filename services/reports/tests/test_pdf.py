"""The report PDF (006 T20; FR-006-26; AC-006-07, 14; plan A16; BR-006-06).

PDFs are built with page compression off, so headings and texts can be read from the bytes."""

import io
import re

from getaudits_reports.model import FileOut, Logo, ReportModel
from getaudits_reports.pdf import render
from PIL import Image

from .test_reports import get, seed

HEADINGS = {
    "history": b"History",
    "summary": b"Summary",
    "sections": b"Score by section",
    "failed": b"Failed answers",
    "answers": b"Answers",
    "actions": b"Actions",
    "setup": b"Setup",
    "confidentiality": b"Confidentiality",
}


def png(width: int = 40, height: int = 20) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(out, "PNG")
    return out.getvalue()


def model_of(api, tenant, in_tenant, internal) -> ReportModel:
    audit_id = seed(in_tenant, internal, tenant)
    r = get(api, tenant, audit_id)
    assert r.status_code == 200, r.text
    return ReportModel.model_validate(r.json())


def images_in(pdf: bytes) -> int:
    """Images drawn on the pages (the same picture is stored once and drawn each time)."""
    return len(re.findall(rb"/FormXob\.\w+ Do", pdf))


def no_images(_: FileOut) -> bytes | None:
    return None


def test_ac_006_07_the_pdf_has_the_screen_parts_in_the_same_order(api, tenant, in_tenant, internal):
    model = model_of(api, tenant, in_tenant, internal)
    model.confidentiality = "For internal use only."
    pdf = render(model, images=lambda f: png(), logos={}, compress=False)
    assert pdf.startswith(b"%PDF")
    # Score, rating, failed answer and the photo, as on the screen.
    assert b"66.7%" in pdf
    assert b"Poor" in pdf
    assert b"Is the fire door shut?" in pdf
    assert b"Wedged open" in pdf
    assert images_in(pdf) == 2  # the photo, once under failed answers and once under answers
    found = [pdf.index(HEADINGS[p]) for p in model.parts if p in HEADINGS]
    assert found == sorted(found)
    assert b"Page 1" in pdf


def test_ac_006_14_confidentiality_shows_and_the_secondary_logo_does_not(
    api, tenant, in_tenant, internal
):
    model = model_of(api, tenant, in_tenant, internal)
    model.confidentiality = "Confidential: do not share."
    model.logos.primary = Logo(logo_id="1" * 32, placement="left")
    model.logos.secondary = None
    logos = {"1" * 32: png(), "2" * 32: png()}
    pdf = render(model, images=no_images, logos=logos, compress=False)
    assert b"Confidential: do not share." in pdf
    assert images_in(pdf) == 1
    model.logos.secondary = Logo(logo_id="2" * 32, placement="right")
    assert images_in(render(model, images=no_images, logos=logos, compress=False)) == 2


def test_parts_left_out_by_the_settings_are_not_drawn(api, tenant, in_tenant, internal):
    model = model_of(api, tenant, in_tenant, internal)
    model.parts = ["header", "summary"]
    pdf = render(model, images=no_images, logos={}, compress=False)
    assert HEADINGS["summary"] in pdf
    for part in ("history", "sections", "failed", "actions", "setup"):
        assert HEADINGS[part] not in pdf, part


def test_texts_are_drawn_as_written_never_as_markup(api, tenant, in_tenant, internal):
    """BR-006-06: values are escaped, so a note cannot change the layout."""
    model = model_of(api, tenant, in_tenant, internal)
    model.failed[0].note = "Fish & chips <b>hot</b>"
    pdf = render(model, images=no_images, logos={}, compress=False)
    # reportlab writes one line as several strings; joined, the markup is there as plain text.
    assert b"Fish & chips <b>hot</b>" in re.sub(rb"\) Tj \(", b"", pdf)


def test_a_photo_that_cannot_be_opened_is_named(api, tenant, in_tenant, internal):
    """Research R4: HEIC and damaged files show by name."""
    model = model_of(api, tenant, in_tenant, internal)
    pdf = render(model, images=lambda f: b"not an image", logos={}, compress=False)
    assert images_in(pdf) == 0
    assert b"door.jpg \\(cannot be shown\\)" in pdf


def test_compressed_pdf_is_smaller(api, tenant, in_tenant, internal):
    model = model_of(api, tenant, in_tenant, internal)
    plain = render(model, images=no_images, logos={}, compress=False)
    packed = render(model, images=no_images, logos={})
    assert packed.startswith(b"%PDF") and len(packed) < len(plain)


def test_no_report_text_claims_compliance(api, tenant, in_tenant, internal):
    """BR-006-06: the service's own words never claim compliance or certification."""
    model = model_of(api, tenant, in_tenant, internal)
    pdf = render(model, images=no_images, logos={}, compress=False).lower()
    for word in (b"compliant", b"certified", b"certification", b"compliance"):
        assert word not in pdf


def test_summary_tables_pdf_escapes_and_names_empty_tables():
    """T21: summary PDFs are plain headed tables; values are escaped like the report's."""
    from getaudits_reports.pdf import render_tables

    pdf = render_tables(
        "Audit summary",
        ["Audits: 2"],
        [("By location", ["Location", "Audits"], [["<b>North</b> & Co", 2]]), ("Empty", ["A"], [])],
        compress=False,
    )
    text = re.sub(rb"\) Tj \(", b"", pdf)
    assert pdf.startswith(b"%PDF")
    assert b"Audit summary" in text and b"Audits: 2" in text
    assert b"<b>North</b> & Co" in text
    assert b"None" in text


def test_the_person_seen_and_group_audit_show_only_when_recorded(api, tenant, in_tenant, internal):
    """009 T21 (FR-009-26, 28): the report carries the person seen and the group audit."""
    model = model_of(api, tenant, in_tenant, internal)
    assert (model.header.person_seen_name, model.header.group_name) == (None, None)
    plain = render(model, images=no_images, logos={}, compress=False)
    assert b"Person seen" not in plain and b"Group audit" not in plain
    model.header.person_seen_name = "Priya Shah"
    model.header.group_name = "Opening checks"
    pdf = render(model, images=no_images, logos={}, compress=False)
    assert b"Priya Shah" in pdf and b"Opening checks" in pdf


def test_the_report_reads_the_person_seen_from_the_audit(api, tenant, in_tenant, internal):
    audit_id = seed(in_tenant, internal, tenant)
    audits = internal[0]
    read = audits.answers[(tenant, audit_id)]
    read["audit"] |= {"personSeenName": "Priya Shah", "groupName": "Opening checks"}
    header = get(api, tenant, audit_id).json()["header"]
    assert (header["personSeenName"], header["groupName"]) == ("Priya Shah", "Opening checks")


def fill(hex_colour: str) -> bytes:
    """How reportlab writes a fill colour in an uncompressed page stream."""
    from reportlab.lib import colors
    from reportlab.lib.rl_accel import fp_str

    c = colors.HexColor(hex_colour)
    return f"{fp_str(c.red, c.green, c.blue)} rg".encode()


NAVY, BLUE, FAIL_MARK = "#0B1F3A", "#2563EB", "#D2401A"


def test_ac_015_07_the_statement_records_without_certifying(api, tenant, in_tenant, internal):
    """015 T5 (FR-015-08 to 10; BR-015-03)."""
    model = model_of(api, tenant, in_tenant, internal)
    pdf = render(model, images=no_images, logos={}, compress=False)
    assert b"Submitted and recorded" in pdf
    assert b"66.7%" in pdf
    assert re.search(rb"Page 1 of \d+", pdf)
    assert model.report_no.encode() in pdf
    for word in (b"certified", b"compliant", b"approved"):
        assert word not in pdf.lower()
    # The navy title band, the section bars over a pale track, and the strip's failed mark.
    assert fill(NAVY) in pdf and fill(BLUE) in pdf
    assert fill(FAIL_MARK) in pdf


def test_an_unscored_report_says_so_and_keeps_its_strip(api, tenant, in_tenant, internal):
    model = model_of(api, tenant, in_tenant, internal)
    model.score.percentage = None
    pdf = render(model, images=no_images, logos={}, compress=False)
    assert fill(FAIL_MARK) in pdf
    assert b"Not scored" in pdf


def test_summary_tables_carry_the_band_and_the_page_count():
    from getaudits_reports.pdf import render_tables

    pdf = render_tables("Action summary", [], [("Open", ["A"], [[1]])], compress=False)
    assert fill(NAVY) in pdf
    assert b"Page 1 of 1" in pdf
