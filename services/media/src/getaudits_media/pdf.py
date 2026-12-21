"""The media report PDF (009 T9; FR-009-12; AC-009-05; plan A8).

A4 portrait. A cover with the title, who asked for it and when, the filters the gallery showed
and the item count; then one page per item: the photo (scaled to fit) or the file's kind and
name, with its question, answer, comment, record, place and when and by whom it was captured, in
the location's time zone. A photo Pillow cannot open, or one that could not be fetched, is named
instead of shown. Every value is escaped before it is drawn, so a comment or a file name can
never change the layout. The report states what was recorded; it claims no compliance.
"""

from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable

MARGIN = 1.8 * cm
PHOTO_WIDTH = A4[0] - 2 * MARGIN
PHOTO_HEIGHT = 13 * cm
GRID = colors.HexColor("#c8ccd2")
HEAD_FILL = colors.HexColor("#eef0f3")
KINDS = {"photo": "Photo", "video": "Video", "document": "Document"}

_styles = getSampleStyleSheet()
TITLE = ParagraphStyle("ga-title", parent=_styles["Title"], fontSize=20, spaceAfter=8)
H2 = ParagraphStyle("ga-h2", parent=_styles["Heading2"], spaceBefore=10, spaceAfter=4)
BODY = ParagraphStyle("ga-body", parent=_styles["BodyText"], fontSize=9.5, leading=12)
SMALL = ParagraphStyle("ga-small", parent=BODY, fontSize=8.5, textColor=colors.HexColor("#4a4f57"))


@dataclass(frozen=True)
class Cover:
    title: str
    made_by: str | None
    made_at: datetime
    filters: Sequence[tuple[str, str]]
    asked: int
    left_out: int


Pictures = Callable[[str], bytes | None]


def _p(text: object, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def local_time(value: datetime | None, zone: str | None) -> str:
    if value is None:
        return ""
    try:
        tz = ZoneInfo(zone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        tz, zone = ZoneInfo("UTC"), "UTC"
    return f"{value.astimezone(tz).strftime('%d %b %Y %H:%M')} ({zone or 'UTC'})"


def _table(rows: list[tuple[str, object]]) -> Table:
    data = [[_p(label, SMALL), _p(value)] for label, value in rows if value not in (None, "")]
    table = Table(data, colWidths=[4.2 * cm, PHOTO_WIDTH - 4.2 * cm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, GRID),
                ("BACKGROUND", (0, 0), (0, -1), HEAD_FILL),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _picture(data: bytes | None) -> Image | None:
    """A scaled image, or None when Pillow cannot open the bytes."""
    if not data:
        return None
    try:
        with PILImage.open(io.BytesIO(data)) as probe:
            probe.verify()
        with PILImage.open(io.BytesIO(data)) as opened:
            width, height = opened.size
    except Exception:
        return None
    if not width or not height:
        return None
    scale = min(1.0, PHOTO_WIDTH / width, PHOTO_HEIGHT / height)
    return Image(io.BytesIO(data), width=width * scale, height=height * scale)


def _cover(cover: Cover) -> list[Flowable]:
    out: list[Flowable] = [
        _p(cover.title, TITLE),
        _p(f"Made by {cover.made_by or 'a former user'} on {local_time(cover.made_at, 'UTC')}"),
        Spacer(1, 0.4 * cm),
        _p("Filters used", H2),
    ]
    if cover.filters:
        out.append(_table([(label, value) for label, value in cover.filters]))
    else:
        out.append(_p("None: the items were chosen by hand."))
    out.append(_p("Items", H2))
    count = cover.asked - cover.left_out
    out.append(_p(f"{count} item{'s' if count != 1 else ''} follow, one per page."))
    if cover.left_out:
        out.append(
            _p(
                f"{cover.left_out} chosen item{'s were' if cover.left_out != 1 else ' was'}"
                " removed from the gallery before the report was made and "
                f"{'are' if cover.left_out != 1 else 'is'} not included."
            )
        )
    return out


def _date(value: date | None) -> str:
    return value.strftime("%d %b %Y") if value else ""


def _item(item: dict, picture: bytes | None) -> list[Flowable]:
    kind = KINDS.get(item["kind"], "File")
    out: list[Flowable] = [_p(item["record_title"] or item["file_name"], H2)]
    image = _picture(picture) if item["kind"] == "photo" else None
    if image is not None:
        out.append(image)
    else:
        out.append(_p(f"{kind}: {item['file_name']}", SMALL))
    out.append(Spacer(1, 0.3 * cm))
    source = "Audit" if item["source"] == "audit" else "Action"
    place = ", ".join(x for x in (item["location_name"], item["company_name"]) if x)
    score = item["percentage"]
    out.append(
        _table(
            [
                ("Question", item["question_text"]),
                ("Answer", item["answer"]),
                ("Comment", item["comment"]),
                ("Failed question", "Yes" if item["failed"] else ""),
                (source, item["record_title"]),
                ("Report number", item["report_no"]),
                ("Score", "" if score is None else f"{float(score):g}%"),
                ("Action status", (item["action_status"] or "").replace("_", " ").capitalize()),
                ("Checklist", item["checklist_name"]),
                ("Location", place),
                ("Audit date", _date(item["audit_date"])),
                ("Captured", local_time(item["captured_at"], item["time_zone"])),
                ("Captured by", item["captured_by_name"]),
                ("File", f"{item['file_name']} ({kind.lower()})"),
            ]
        )
    )
    return out


def render(
    cover: Cover, items: Sequence[dict], pictures: Pictures, *, compress: bool = True
) -> tuple[bytes, int]:
    """The PDF bytes and its page count. `pictures` gives a photo item's bytes by id (None when
    it could not be fetched). `compress=False` is for tests, which read the text."""
    out = io.BytesIO()
    footer = cover.title

    def page(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#4a4f57"))
        canvas.drawString(MARGIN, 1.0 * cm, footer[:120])
        canvas.drawRightString(A4[0] - MARGIN, 1.0 * cm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=cover.title,
        author="GetAudits",
        pageCompression=1 if compress else 0,
        invariant=1,
    )
    story: list[Flowable] = _cover(cover)
    for item in items:
        story.append(PageBreak())
        story.extend(_item(item, pictures(item["id"])))
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return out.getvalue(), doc.page
