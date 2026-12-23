"""The report PDF (006 T20; FR-006-26; AC-006-07, 14; plan A16; research R4; BR-006-06).

`render` draws a `ReportModel` with `reportlab`: A4 portrait, the parts in the model's order (the
same order the screen uses), score by section as a bar chart with its table, photos scaled to at
most 8 cm wide. A photo Pillow cannot open (HEIC, a damaged file) is shown by its name. Every
value is escaped before it is drawn, so a note or a name can never change the layout.
"""

from __future__ import annotations

import io
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import override
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image as PILImage
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Circle, Drawing, String, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable

from getaudits_reports.model import AnswerItem, FileOut, Logo, ReportModel

PHOTO_WIDTH = 8 * cm
LOGO_HEIGHT = 1.6 * cm
MARGIN = 1.8 * cm
RING_SIZE = 2.6 * cm
# The brand palette (015 FR-015-08; 014 plan, Tokens): navy band, dark slate text, hairlines,
# brand blue for the score; red only for failed answers.
NAVY = colors.HexColor("#0B1F3A")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
HAIRLINE = colors.HexColor("#CBD5E1")
HEAD_FILL = colors.HexColor("#F1F5F9")
BLUE = colors.HexColor("#2563EB")
TRACK = colors.HexColor("#E2E8F0")
FAILED = colors.HexColor("#B3261E")

_styles = getSampleStyleSheet()
TITLE = ParagraphStyle(
    "ga-title", parent=_styles["Title"], fontSize=18, leading=22, spaceAfter=6, textColor=INK
)
BAND = ParagraphStyle("ga-band", parent=TITLE, alignment=0, spaceAfter=0, textColor=colors.white)
H2 = ParagraphStyle(
    "ga-h2",
    parent=_styles["Heading2"],
    fontSize=12.5,
    leading=16,
    spaceBefore=14,
    spaceAfter=5,
    textColor=NAVY,
)
H3 = ParagraphStyle("ga-h3", parent=_styles["Heading3"], spaceBefore=8, spaceAfter=2, textColor=INK)
BODY = ParagraphStyle(
    "ga-body", parent=_styles["BodyText"], fontSize=9.5, leading=12.5, textColor=INK
)
SMALL = ParagraphStyle("ga-small", parent=BODY, fontSize=8.5, textColor=MUTED)
BAD = ParagraphStyle("ga-bad", parent=BODY, textColor=FAILED)
QUESTION = ParagraphStyle("ga-q", parent=BODY, fontName="Helvetica-Bold")

Images = Callable[[FileOut], bytes | None]


def _p(text: object, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _local(value: datetime | None, zone: str) -> str:
    if value is None:
        return ""
    try:
        tz = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("UTC")
    return value.astimezone(tz).strftime("%d %b %Y %H:%M")


def _pct(value: float | None) -> str:
    return "Not scored" if value is None else f"{value:g}%"


def _table(rows: list[list[object]], widths: list[float] | None = None) -> Table:
    data = [[c if isinstance(c, Flowable) else _p(c) for c in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, HAIRLINE),
                ("BACKGROUND", (0, 0), (-1, 0), HEAD_FILL),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _band(title: str, width: float) -> Table:
    """The title in white on a navy band across the page (FR-015-08)."""
    band = Table([[_p(title, BAND)]], colWidths=[width], hAlign="LEFT")
    band.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
            ]
        )
    )
    return band


def _ring(percentage: float) -> Drawing:
    """The score as a blue ring over a pale track with the figure inside: the PDF form of the
    screen's `Instrument` (FR-015-09)."""
    size = RING_SIZE
    centre, radius = size / 2, size / 2
    share = max(0.0, min(100.0, percentage)) / 100
    ring = Drawing(size, size)
    ring.add(Circle(centre, centre, radius, fillColor=TRACK, strokeColor=None))
    if share >= 1:
        ring.add(Circle(centre, centre, radius, fillColor=BLUE, strokeColor=None))
    elif share > 0:
        ring.add(
            Wedge(centre, centre, radius, 90 - 360 * share, 90, fillColor=BLUE, strokeColor=None)
        )
    ring.add(Circle(centre, centre, radius * 0.78, fillColor=colors.white, strokeColor=None))
    ring.add(
        String(
            centre,
            centre - 4.5,
            _pct(percentage),
            textAnchor="middle",
            fontName="Helvetica-Bold",
            fontSize=13,
            fillColor=INK,
        )
    )
    return ring


def _numbered(left: str) -> type[Canvas]:
    """A canvas that keeps its pages until the end, so each footer can say "Page N of M"
    (FR-015-10)."""

    class Numbered(Canvas):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self._kept: list[dict] = []

        @override
        def showPage(self) -> None:
            self._kept.append(dict(self.__dict__))
            self._startPage()

        @override
        def save(self) -> None:
            total = len(self._kept)
            for state in self._kept:
                self.__dict__.update(state)
                self._footer(total)
                super().showPage()
            super().save()

        def _footer(self, total: int) -> None:
            self.saveState()
            self.setStrokeColor(HAIRLINE)
            self.setLineWidth(0.5)
            self.line(MARGIN, 1.35 * cm, A4[0] - MARGIN, 1.35 * cm)
            self.setFont("Helvetica", 7.5)
            self.setFillColor(MUTED)
            self.drawString(MARGIN, 1.0 * cm, left)
            self.drawRightString(A4[0] - MARGIN, 1.0 * cm, f"Page {self._pageNumber} of {total}")
            self.restoreState()

    return Numbered


def _picture(data: bytes | None, max_width: float, max_height: float | None = None) -> Image | None:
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
    scale = min(1.0, max_width / width)
    if max_height is not None:
        scale = min(scale, max_height / height)
    return Image(io.BytesIO(data), width=width * scale, height=height * scale)


class _Builder:
    def __init__(self, model: ReportModel, images: Images, logos: Mapping[str, bytes]) -> None:
        self.m = model
        self.images = images
        self.logos = logos
        self.zone = model.header.time_zone
        self.width = A4[0] - 2 * MARGIN

    # Parts -------------------------------------------------------------------------------------

    def header(self) -> list[Flowable]:
        m, h = self.m, self.m.header
        out: list[Flowable] = []
        logo_row = self._logos()
        if logo_row is not None:
            out.append(logo_row)
        out.append(_band(m.title, self.width))
        out.append(Spacer(1, 6))
        out.append(
            _p(
                f"Submitted and recorded on {_local(h.submitted_local, self.zone)} ({self.zone})",
                SMALL,
            )
        )
        if m.description:
            out.append(Spacer(1, 4))
            out.append(_p(m.description))
        out.append(Spacer(1, 8))
        address = ""
        if h.address is not None:
            parts = [h.address.street, h.address.city, h.address.state, h.address.postcode]
            address = ", ".join(p for p in [*parts, h.address.country] if p)
        location = f"{h.location_name} ({h.location_code})" if h.location_code else h.location_name
        s = m.score
        rows = [
            ["Report", m.report_no],
            ["Checklist", f"{h.checklist_name} (version {h.version_number})"],
            ["Company", h.company_name],
            ["Location", location],
            ["Address", address or "Not recorded"],
            ["Audit date", f"{h.audit_date.day} {h.audit_date:%B %Y}"],
            ["Auditor", h.auditor_name],
            *([["Person seen", h.person_seen_name]] if h.person_seen_name else []),
            *([["Group audit", h.group_name]] if h.group_name else []),
            [
                "Score",
                f"{s.score:g} of {s.max_score:g} ({_pct(s.percentage)}), {s.rating_label}",
            ],
            ["Failed", str(s.failed_count)],
        ]
        ringed = s.percentage is not None
        details_width = self.width - (RING_SIZE + 0.8 * cm if ringed else 0)
        table = Table(
            [[_p(k, SMALL), _p(v)] for k, v in rows],
            colWidths=[3.5 * cm, details_width - 3.5 * cm],
            hAlign="LEFT",
        )
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.25, HAIRLINE),
                ]
            )
        )
        if s.percentage is None:
            out.append(table)
            return out
        pair = Table(
            [[_ring(s.percentage), table]],
            colWidths=[RING_SIZE + 0.8 * cm, details_width],
            hAlign="LEFT",
        )
        pair.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    # The details keep the band's right edge: no padding around the cells.
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        out.append(pair)
        return out

    def history(self) -> list[Flowable]:
        rows: list[list[object]] = [["Report", "Audit date", "Score", "Rating"]]
        for point in self.m.history:
            label = f"{point.report_no} (this audit)" if point.current else point.report_no
            rows.append(
                [
                    label,
                    f"{point.audit_date.day} {point.audit_date:%b %Y}",
                    _pct(point.percentage),
                    (point.rating or "").replace("_", " ").capitalize(),
                ]
            )
        return [_p("History", H2), _table(rows)]

    def summary(self) -> list[Flowable]:
        return [_p("Summary", H2), _p(self.m.summary)]

    def sections(self) -> list[Flowable]:
        out: list[Flowable] = [_p("Score by section", H2)]
        if not self.m.sections:
            out.append(_p("This checklist is not scored."))
            return out
        chart = Drawing(self.width, 5 * cm)
        bars = VerticalBarChart()
        bars.x, bars.y = 1.2 * cm, 0.8 * cm
        bars.width, bars.height = self.width - 1.6 * cm, 3.8 * cm
        bars.data = [[s.percentage or 0 for s in self.m.sections]]
        bars.valueAxis.valueMin, bars.valueAxis.valueMax, bars.valueAxis.valueStep = 0, 100, 25
        bars.categoryAxis.categoryNames = [s.title[:18] or "Section" for s in self.m.sections]
        bars.categoryAxis.labels.fontSize = 7
        bars.categoryAxis.labels.fillColor = MUTED
        bars.valueAxis.labels.fillColor = MUTED
        bars.categoryAxis.strokeColor = bars.valueAxis.strokeColor = HAIRLINE
        bars.bars[0].fillColor = BLUE
        bars.bars[0].strokeColor = None
        chart.add(bars)
        out.append(chart)
        rows: list[list[object]] = [["Section", "Actual", "Target", "Percentage"]]
        for s in self.m.sections:
            rows.append(
                [s.title or "Section", f"{s.score:g}", f"{s.max_score:g}", _pct(s.percentage)]
            )
        out.append(_table(rows))
        return out

    def failed(self) -> list[Flowable]:
        out: list[Flowable] = [_p("Failed answers", H2)]
        if not self.m.failed:
            out.append(_p("No failed answers."))
        for item in self.m.failed:
            out.extend(self._answer(item))
        return out

    def answers(self) -> list[Flowable]:
        out: list[Flowable] = [_p("Answers", H2)]
        for group in self.m.answers:
            out.append(_p(group.section_title or group.page_title or "Section", H3))
            for item in group.items:
                out.extend(self._answer(item))
        return out

    def actions(self) -> list[Flowable]:
        out: list[Flowable] = [_p("Actions", H2)]
        if not self.m.actions:
            out.append(_p("No actions were raised."))
            return out
        rows: list[list[object]] = [["Number", "Title", "Status", "Priority", "Due", "Assigned to"]]
        for a in self.m.actions:
            rows.append(
                [
                    a.number,
                    a.title,
                    a.status.replace("_", " ").capitalize(),
                    a.priority or "",
                    _local(a.due_at, self.zone),
                    ", ".join(n for n in a.assignees if n),
                ]
            )
        widths = [2.3 * cm, 5.4 * cm, 2.2 * cm, 1.9 * cm, 2.8 * cm]
        out.append(_table(rows, [*widths, self.width - sum(widths)]))
        return out

    def setup(self) -> list[Flowable]:
        out: list[Flowable] = [_p("Setup", H2)]
        if not self.m.setup:
            out.append(_p("No setup answers."))
            return out
        rows: list[list[object]] = [["Field", "Answer"]]
        rows.extend([s.name, s.value] for s in self.m.setup)
        out.append(_table(rows, [5 * cm, self.width - 5 * cm]))
        return out

    def confidentiality(self) -> list[Flowable]:
        if not self.m.confidentiality:
            return []
        return [_p("Confidentiality", H2), _p(self.m.confidentiality, SMALL)]

    # Pieces ------------------------------------------------------------------------------------

    def _answer(self, item: AnswerItem) -> list[Flowable]:
        rows: list[Flowable] = [
            _p(item.text, QUESTION),
            _p(item.answer, BAD if item.failed else BODY),
        ]
        if item.note:
            rows.append(_p(f"Note: {item.note}", SMALL))
        for f in item.files:
            picture = _picture(self.images(f), PHOTO_WIDTH) if f.kind == "photo" else None
            if picture is not None:
                rows.append(picture)
            elif f.kind == "photo":
                rows.append(_p(f"Photo: {f.file_name} (cannot be shown)", SMALL))
            else:
                rows.append(_p(f"File: {f.file_name}", SMALL))
        return [KeepTogether(rows), Spacer(1, 4)]

    def _logo(self, logo: Logo | None) -> Image | None:
        if logo is None:
            return None
        return _picture(self.logos.get(logo.logo_id), self.width / 3, LOGO_HEIGHT)

    def _logos(self) -> Table | None:
        """Up to two logos in a row of three cells: left, centre, right (FR-006-27)."""
        cells: list[object] = ["", "", ""]
        slot = {"left": 0, "centre": 1, "right": 2}
        drawn = False
        for logo in (self.m.logos.primary, self.m.logos.secondary):
            picture = self._logo(logo)
            if picture is None or logo is None:
                continue
            index = slot[logo.placement]
            if cells[index] != "":
                index = next((i for i, c in enumerate(cells) if c == ""), index)
            cells[index] = picture
            drawn = True
        if not drawn:
            return None
        row = Table([cells], colWidths=[self.width / 3] * 3, hAlign="LEFT")
        row.setStyle(
            TableStyle(
                [
                    ("ALIGN", (0, 0), (0, 0), "LEFT"),
                    ("ALIGN", (1, 0), (1, 0), "CENTER"),
                    ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        return row

    def story(self) -> list[Flowable]:
        out: list[Flowable] = []
        for part in self.m.parts:
            out.extend(getattr(self, part)())
        return out


def render(
    model: ReportModel,
    *,
    images: Images,
    logos: Mapping[str, bytes],
    compress: bool = True,
) -> bytes:
    """The PDF bytes. `images` gives a photo's bytes (None when it cannot be fetched); `logos`
    maps logo ids to their bytes. `compress=False` is for tests, which read the text."""
    out = io.BytesIO()
    footer = f"{model.title}  |  {model.report_no}"
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=f"{model.title} {model.report_no}",
        author="GetAudits",
        pageCompression=1 if compress else 0,
        invariant=1,
    )
    doc.build(_Builder(model, images, logos).story(), canvasmaker=_numbered(footer))
    return out.getvalue()


def render_tables(
    title: str,
    lines: list[str],
    tables: list[tuple[str, list[str], list[list[object]]]],
    *,
    compress: bool = True,
) -> bytes:
    """A plain PDF of headed tables (summary reports, T21): a title, a few lines of text, then
    each table with its heading and header row. Every value is escaped."""
    out = io.BytesIO()
    width = A4[0] - 2 * MARGIN
    story: list[Flowable] = [_band(title, width), Spacer(1, 8)]
    story.extend(_p(line) for line in lines)
    for heading, header, rows in tables:
        story.append(Spacer(1, 0.4 * cm))
        story.append(_p(heading, H2))
        if rows:
            story.append(_table([header, *rows]))
        else:
            story.append(_p("None", SMALL))
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=title,
        author="GetAudits",
        pageCompression=1 if compress else 0,
        invariant=1,
    )
    doc.build(story, canvasmaker=_numbered(title))
    return out.getvalue()
