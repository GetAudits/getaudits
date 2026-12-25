"""Look inside an uploaded file before keeping it (feature 026 T3; FR-026-08, 09).

`refusal(content_type, data)` says why a file is not kept, or None. It checks that the content is
the type it claims, and refuses the ways a document carries a program: scripts, launched programs
and attached files in a PDF; macros, controls, embedded programs and linked templates in an Office
file; an archive hidden behind a photo; an archive that unpacks to far more than its size.

These are GetAudits' own checks on file structure. They are not an antivirus product: they do not
know lists of known malware, and nothing here should be described as if they did. Files are also
never run or opened by a service, sit in private buckets and are served with their checked type.
"""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from dataclasses import dataclass

from getaudits_shared.blobs import CSV, DOC, DOCX, HEAD_BYTES, XLS, XLSX, BlobStore, matches

MB = 1024 * 1024
MAX_UNPACKED = 200 * MB
MAX_ENTRIES = 5000
MAX_PART = 5 * MB  # the small XML parts that are read here

# The harmless text every malware checker recognises, so the refusal can be tried for real. Kept
# in two parts so this file is not itself taken for one.
TEST_FILE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


@dataclass(frozen=True)
class Refusal:
    code: str
    message: str


WRONG_TYPE = Refusal("unsupported_file", "The file's content does not match its type")


def _unsafe(why: str) -> Refusal:
    return Refusal("unsafe_file", f"This file was not kept: {why}")


def refusal(content_type: str, data: bytes) -> Refusal | None:
    if not matches(content_type, data[:HEAD_BYTES]):
        return WRONG_TYPE
    if TEST_FILE in data:
        return _unsafe("it is a test file for malware checks.")
    if content_type == "application/pdf":
        return _pdf(data)
    if content_type in (DOCX, XLSX):
        return _office(content_type, data)
    if content_type in (DOC, XLS):
        return _old_office(data)
    if content_type == CSV:
        return WRONG_TYPE if b"\x00" in data else None
    return _picture(data)


def stored_refusal(store: BlobStore, key: str, content_type: str) -> Refusal | None:
    """`refusal` for a file in the store. A file that is not there is the caller's to report."""
    data = store.get(key)
    return None if data is None else refusal(content_type, data)


_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")
_PDF_WHY = {
    b"/JavaScript": "the PDF contains a script. Print it to a new PDF and upload that.",
    b"/Launch": "the PDF starts a program. Print it to a new PDF and upload that.",
    b"/EmbeddedFile": "the PDF has another file inside it. Upload that file on its own.",
    b"/RichMedia": "the PDF contains a program or video. Print it to a new PDF and upload that.",
}
_LOCKED = "the PDF is locked, so it could not be checked. Remove its password and try again."


def _names(data: bytes) -> bytes:
    """PDF names may spell any letter as #xx; put the letters back."""
    return _ESCAPE.sub(lambda m: bytes([int(m[1], 16)]), data)


def _pdf_names(data: bytes) -> Refusal | None:
    plain = _names(data)
    return next((_unsafe(why) for name, why in _PDF_WHY.items() if name in plain), None)


def _pdf(data: bytes) -> Refusal | None:
    found = _pdf_names(data)
    if found:
        return found
    # Newer PDFs pack their objects into compressed object streams, so those are unpacked too.
    unpacked = 0
    at = 0
    while (at := data.find(b"stream", at)) >= 0:
        start = at + len(b"stream")
        at = start
        if data[start - 9 : start] == b"endstream":
            continue
        opened = data.rfind(b"obj", max(0, start - 4096), start)
        head = _names(data[max(opened, 0) : start])
        if opened < 0 or b"/ObjStm" not in head:
            continue
        if b"/Encrypt" in data:
            return _unsafe(_LOCKED)
        body = data[start:].lstrip(b"\r\n") if len(data) - start < 64 else data[start:]
        body = body[2:] if body[:2] == b"\r\n" else body[1:] if body[:1] == b"\n" else body
        if b"/FlateDecode" not in head and b"/Fl " not in head:
            if b"/Filter" in head:
                return _unsafe(_LOCKED)
            continue  # not packed: its names were in the first look
        try:
            unpacker = zlib.decompressobj()
            content = unpacker.decompress(body, MAX_UNPACKED - unpacked)
        except zlib.error:
            return _unsafe("the PDF is damaged, so it could not be checked.")
        unpacked += len(content)
        if unpacker.unconsumed_tail and unpacked >= MAX_UNPACKED:
            return _unsafe("the PDF unpacks to far more than its size.")
        found = _pdf_names(content)
        if found:
            return found
    return None


_MACRO = "it contains a macro. Save it without macros and upload that."
_LINKED = re.compile(rb"attachedTemplate|oleObject|/frame\b|externalLinkPath", re.I)


def _office(content_type: str, data: bytes) -> Refusal | None:
    main = "word/" if content_type == DOCX else "xl/"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as pack:
            parts = pack.infolist()
            if len(parts) > MAX_ENTRIES or sum(p.file_size for p in parts) > MAX_UNPACKED:
                return _unsafe("it unpacks to far more than its size.")
            names = [p.filename.lower() for p in parts]
            if "[content_types].xml" not in names or not any(n.startswith(main) for n in names):
                return WRONG_TYPE
            if any("vbaproject" in n or "/activex/" in n or "macrosheets/" in n for n in names):
                return _unsafe(_MACRO)
            if any("/embeddings/" in n and not n.endswith((".xlsx", ".docx")) for n in names):
                return _unsafe("it has another file inside it. Upload that file on its own.")
            for part, name in zip(parts, names, strict=True):
                if name != "[content_types].xml" and not name.endswith(".rels"):
                    continue
                with pack.open(part) as f:
                    xml = f.read(MAX_PART + 1)
                if len(xml) > MAX_PART:
                    return _unsafe("it is damaged, so it could not be checked.")
                if b"macroenabled" in xml.lower():
                    return _unsafe(_MACRO)
                if any(
                    b"External" in link and _LINKED.search(link)
                    for link in re.findall(rb"<Relationship\b[^>]*>", xml)
                ):
                    return _unsafe("it loads content from another address when it is opened.")
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError):
        return _unsafe("it is damaged or locked, so it could not be checked.")
    return None


def _old_office(data: bytes) -> Refusal | None:
    """Older Word and Excel files name their parts in 16-bit text."""
    if "_VBA_PROJECT".encode("utf-16-le") in data:
        return _unsafe(_MACRO)
    if "Ole10Native".encode("utf-16-le") in data:
        return _unsafe("it has another file inside it. Upload that file on its own.")
    return None


def _picture(data: bytes) -> Refusal | None:
    """Phones add things after a photo, so only a readable archive there is refused."""
    if b"PK\x05\x06" in data[-(64 * 1024 + 22) :]:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as pack:
                if pack.infolist():
                    return _unsafe("the picture has an archive hidden in it.")
        except zipfile.BadZipFile:
            return None
    return None
