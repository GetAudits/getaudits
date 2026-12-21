"""Files for Convert document (feature 010 T6; FR-010-08; plan A8).

What may be converted: one PDF (up to 20 MB and 50 pages), one Word file (.docx, up to 10 MB) or
up to 5 photos (JPEG or PNG, up to 5 MB each). Each file's type is told from its bytes, never
from its name, before anything is sent to the model.

PDF pages are counted from the page objects, also those packed in compressed object streams; a
PDF whose pages cannot be found (for example an encrypted one) is refused rather than sent. Word
text is read from `word/document.xml` with the standard library: paragraphs in order, headings
marked, and a page marker wherever Word recorded a page break, so unreadable items can be given
a page.
"""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from dataclasses import dataclass
from typing import Literal
from xml.etree import ElementTree as ET

from getaudits_shared.blobs import DOCX, matches

PDF = "application/pdf"
JPEG = "image/jpeg"
PNG = "image/png"
MB = 1024 * 1024
LIMITS: dict[str, int] = {PDF: 20 * MB, DOCX: 10 * MB, JPEG: 5 * MB, PNG: 5 * MB}
MAX_PAGES = 50
MAX_PHOTOS = 5
# A .docx is a zip: its text part may not unpack to more than this (zip bomb guard).
MAX_DOCUMENT_XML = 30 * MB
MAX_TEXT = 400_000  # characters of Word text sent to the model

Kind = Literal["pdf", "word", "photos"]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

FILES_RULE = (
    "Send one PDF (up to 20 MB and 50 pages), one Word file (.docx, up to 10 MB)"
    " or up to 5 photos (JPEG or PNG, up to 5 MB each)."
)


class DocumentError(ValueError):
    """A file that cannot be converted; `code` and the message go to the person."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class FileSpec:
    name: str
    content_type: str
    size: int


def kind_of(files: list[FileSpec]) -> Kind:
    """Which conversion the files make, or DocumentError when the set breaks FR-010-08."""
    types = [f.content_type for f in files]
    if not files or any(t not in LIMITS for t in types):
        raise DocumentError("unsupported_file", FILES_RULE)
    for f in files:
        if f.size < 1 or f.size > LIMITS[f.content_type]:
            raise DocumentError("file_too_large", f"{f.name} is too large. {FILES_RULE}")
    if all(t in (JPEG, PNG) for t in types):
        if len(files) > MAX_PHOTOS:
            raise DocumentError("too_many_files", FILES_RULE)
        return "photos"
    if len(files) != 1:
        raise DocumentError("too_many_files", FILES_RULE)
    return "pdf" if types[0] == PDF else "word"


def check_content(spec: FileSpec, data: bytes) -> None:
    """The uploaded bytes match the declared type and size (checked again on the server)."""
    if not data or not matches(spec.content_type, data[:32]):
        raise DocumentError(
            "unsupported_file", f"{spec.name} does not contain what its type says. {FILES_RULE}"
        )
    if len(data) > LIMITS[spec.content_type]:
        raise DocumentError("file_too_large", f"{spec.name} is too large. {FILES_RULE}")


_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")
_STREAM = re.compile(rb"<<(?P<dict>(?:(?!>>\s*stream).){0,2000}?)>>\s*stream\r?\n", re.S)


def _object_streams(data: bytes):
    """The unpacked content of each compressed object stream in a PDF."""
    for m in _STREAM.finditer(data):
        head = m.group("dict")
        if b"/ObjStm" not in head or b"/FlateDecode" not in head:
            continue
        end = data.find(b"endstream", m.end())
        if end < 0:
            continue
        try:
            yield zlib.decompressobj().decompress(data[m.end() : end], 50 * MB)
        except zlib.error:
            continue


def pdf_pages(data: bytes) -> int:
    """The number of page objects in a PDF, or 0 when none can be found."""
    if b"/Encrypt" in data:
        return 0
    count = len(_PAGE.findall(data))
    for unpacked in _object_streams(data):
        count += len(_PAGE.findall(unpacked))
    return count


def check_pdf(spec: FileSpec, data: bytes) -> int:
    pages = pdf_pages(data)
    if pages == 0:
        raise DocumentError(
            "unreadable_file",
            f"{spec.name} could not be read. Send a PDF that is not password protected.",
        )
    if pages > MAX_PAGES:
        raise DocumentError(
            "too_many_pages", f"{spec.name} has {pages} pages; a PDF may have at most 50."
        )
    return pages


def _document_xml(data: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_DOCUMENT_XML:
                raise DocumentError("file_too_large", "The Word file's text is too large.")
            with z.open(info) as f:
                xml = f.read(MAX_DOCUMENT_XML + 1)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise DocumentError(
            "unsupported_file", f"This is not a Word (.docx) file. {FILES_RULE}"
        ) from exc
    if len(xml) > MAX_DOCUMENT_XML:
        raise DocumentError("file_too_large", "The Word file's text is too large.")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise DocumentError("unreadable_file", "The Word file could not be read.")
    return xml


def _runs(el: ET.Element, breaks: set[str], out: list[str], counted: list[int]) -> None:
    """Text and page breaks under `el`, in order, without entering nested paragraphs (text
    boxes), which are read as their own lines."""
    for child in el:
        tag = child.tag
        if tag == f"{W}p":
            continue
        if tag == f"{W}t" and child.text:
            out.append(child.text)
        elif tag == f"{W}tab":
            out.append(" ")
        elif (tag == f"{W}br" and child.get(f"{W}type") == "page" and "br" in breaks) or (
            tag == f"{W}lastRenderedPageBreak" and "rendered" in breaks
        ):
            counted[0] += 1
        _runs(child, breaks, out, counted)


def _heading(p: ET.Element) -> bool:
    style = p.find(f"{W}pPr/{W}pStyle")
    value = style.get(f"{W}val", "").lower() if style is not None else ""
    return value.startswith(("heading", "title"))


class _Reader:
    def __init__(self, breaks: set[str]) -> None:
        self.breaks = breaks
        self.page = 1
        self.lines = ["Page 1"]

    def _turn(self, n: int) -> None:
        if n:
            self.page += n
            self.lines.append(f"Page {self.page}")

    def paragraph(self, p: ET.Element) -> str:
        parts: list[str] = []
        counted = [0]
        _runs(p, self.breaks, parts, counted)
        self._turn(counted[0])
        return " ".join("".join(parts).split())

    def block(self, el: ET.Element) -> None:
        for child in el:
            if child.tag == f"{W}p":
                text = self.paragraph(child)
                if text:
                    self.lines.append(f"# {text}" if _heading(child) else text)
                # Text boxes hold their own paragraphs.
                for box in child.iter(f"{W}txbxContent"):
                    self.block(box)
            elif child.tag == f"{W}tbl":
                for row in child.iter(f"{W}tr"):
                    cells = []
                    for cell in row.findall(f"{W}tc"):
                        words = [self.paragraph(p) for p in cell.findall(f"{W}p")]
                        cells.append(" ".join(w for w in words if w))
                    if any(cells):
                        self.lines.append(" | ".join(cells))
            elif child.tag == f"{W}sdt":
                content = child.find(f"{W}sdtContent")
                if content is not None:
                    self.block(content)


def word_text(data: bytes) -> str:
    """The Word file's text: headings marked with "#", table rows with cells joined by "|", and
    a "Page N" line where a page starts (Word's recorded page breaks if it saved them, else hard
    page breaks)."""
    xml = _document_xml(data)
    root = ET.fromstring(xml)  # noqa: S314 (DOCTYPE and entities refused above; size capped)
    body = root.find(f"{W}body")
    if body is None:
        raise DocumentError("unreadable_file", "The Word file could not be read.")
    reader = _Reader({"rendered"} if b"lastRenderedPageBreak" in xml else {"br"})
    reader.block(body)
    if not any(not line.startswith("Page ") for line in reader.lines):
        raise DocumentError("unreadable_file", "The Word file has no text to convert.")
    return "\n".join(reader.lines)[:MAX_TEXT]
