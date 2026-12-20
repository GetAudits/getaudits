"""Where attachment and evidence files live (005 T9; FR-005-12; BR-005-07; 005 plan A10; research
R11). Shared since 006 T1 (plan A11): audits attachments and actions evidence use one copy.

`S3BlobStore` keeps files in a private bucket. The browser uploads straight to S3 with a
presigned POST that pins the key, the exact content type and a size of 1 byte to 10 MB, valid
for 10 minutes; downloads use 5-minute signed links. A removed file is tagged `state=removed`
and a bucket lifecycle rule deletes it later, so the service never deletes on request.

`LocalBlobStore` is for local runs and tests only (`GETAUDITS_LOCAL_BLOBS`, never in AWS): files
in a folder, uploads and downloads through the owning service's `/local-files` routes (its
`prefix`, for example `/api/audits`), signed with HMAC so only the forms and links that service
made are accepted.

A file's type is told from its first bytes, never from its name (`sniff`).
"""

from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qs, urlencode

MAX_SIZE = 10 * 1024 * 1024
UPLOAD_SECONDS = 600
LINK_SECONDS = 300
HEAD_BYTES = 32

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOC = "application/msword"
XLS = "application/vnd.ms-excel"
CSV = "text/csv"
KINDS: dict[str, frozenset[str]] = {
    "photo": frozenset({"image/jpeg", "image/png", "image/webp", "image/heic"}),
    "file": frozenset({"application/pdf"}),
    # 008 FR-008-06: a file sent with a "Build it for me" request.
    "request": frozenset({"application/pdf", DOCX, XLSX, DOC, XLS, CSV, "image/jpeg", "image/png"}),
}
_HEIC_BRANDS = (b"heic", b"heix", b"mif1", b"msf1", b"heif")


def allowed(kind: str, content_type: str) -> bool:
    return content_type in KINDS.get(kind, frozenset())


def sniff(head: bytes) -> str | None:
    """The content type the first bytes show (research R11), or None when unknown."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[4:8] == b"ftyp" and head[8:12] in _HEIC_BRANDS:
        return "image/heic"
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def matches(content_type: str, head: bytes) -> bool:
    """Whether a file's first bytes fit the type it claimed (008 T3, research R11).

    Word and Excel files are told apart from other files by their container: Office Open XML
    files (.docx, .xlsx) are zip archives and the older formats (.doc, .xls) are compound
    documents, so the claimed type picks which of the two Office formats is meant. A CSV file is
    text: no NUL byte and valid UTF-8 (a character cut at the end of a full sample is allowed).
    """
    if content_type in (DOCX, XLSX):
        return head.startswith(b"PK\x03\x04")
    if content_type in (DOC, XLS):
        return head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if content_type == CSV:
        if not head or b"\x00" in head:
            return False
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as e:
            # A character cut by the sample boundary is fine; a short file must decode whole.
            return (
                len(head) >= HEAD_BYTES
                and e.start >= len(head) - 3
                and e.reason == "unexpected end of data"
            )
        return True
    return sniff(head) == content_type


def _disposition(file_name: str) -> str:
    safe = "".join(c for c in file_name if c.isprintable() and c not in '"\\') or "file"
    return f'inline; filename="{safe}"'


class BlobStore(Protocol):
    def upload_form(self, key: str, content_type: str, max_size: int) -> dict[str, Any]: ...
    def head(self, key: str) -> bytes | None: ...
    def delete(self, key: str) -> None: ...
    def mark_removed(self, key: str) -> None: ...
    def link(self, key: str, file_name: str, content_type: str) -> str: ...
    # A service's own files (006 T20: report PDFs and logos), written and read by the service.
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes | None: ...


class S3BlobStore:
    def __init__(self, bucket: str, *, client: Any = None) -> None:
        if client is None:
            import boto3

            client = boto3.client("s3")
        self.bucket = bucket
        self.client = client

    def upload_form(self, key: str, content_type: str, max_size: int) -> dict[str, Any]:
        form = self.client.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, max_size]],
            ExpiresIn=UPLOAD_SECONDS,
        )
        return {"url": form["url"], "fields": dict(form["fields"])}

    def head(self, key: str) -> bytes | None:
        from botocore.exceptions import ClientError

        try:
            got = self.client.get_object(
                Bucket=self.bucket, Key=key, Range=f"bytes=0-{HEAD_BYTES - 1}"
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                return None
            raise
        return got["Body"].read()[:HEAD_BYTES]

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes | None:
        from botocore.exceptions import ClientError

        try:
            got = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                return None
            raise
        return got["Body"].read()

    def mark_removed(self, key: str) -> None:
        self.client.put_object_tagging(
            Bucket=self.bucket,
            Key=key,
            Tagging={"TagSet": [{"Key": "state", "Value": "removed"}]},
        )

    def link(self, key: str, file_name: str, content_type: str) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": _disposition(file_name),
            },
            ExpiresIn=LINK_SECONDS,
        )


class LocalBlobStore:
    """Files under a folder; signed upload forms and links served by this service."""

    def __init__(self, folder: str | Path, secret: bytes, *, prefix: str) -> None:
        self.folder = Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.secret = secret
        self.prefix = prefix

    def _path(self, key: str) -> Path:
        parts = key.split("/")
        if not key or any(not p or not all(c.isalnum() or c in "-_" for c in p) for p in parts):
            raise ValueError("invalid key")
        path = (self.folder / Path(*parts)).resolve()
        if self.folder not in path.parents:
            raise ValueError("invalid key")
        return path

    def _sign(self, *values: str) -> str:
        message = "\n".join(values).encode()
        return hmac.new(self.secret, message, hashlib.sha256).hexdigest()

    def upload_form(
        self, key: str, content_type: str, max_size: int, *, now: float | None = None
    ) -> dict[str, Any]:
        self._path(key)
        expires = str(int((now if now is not None else time.time()) + UPLOAD_SECONDS))
        fields = {
            "key": key,
            "Content-Type": content_type,
            "x-max-size": str(max_size),
            "x-expires": expires,
        }
        fields["x-signature"] = self._sign(
            "upload", key, content_type, fields["x-max-size"], expires
        )
        return {"url": f"{self.prefix}/local-files/upload", "fields": fields}

    def check_upload(
        self, fields: dict[str, str], *, now: float | None = None
    ) -> tuple[str, str, int]:
        """The key, content type and size limit of a form this store signed; ValueError else."""
        try:
            key, content_type = fields["key"], fields["Content-Type"]
            max_size, expires, signature = (
                fields["x-max-size"],
                fields["x-expires"],
                fields["x-signature"],
            )
        except KeyError as exc:
            raise ValueError("incomplete form") from exc
        expected = self._sign("upload", key, content_type, max_size, expires)
        if not hmac.compare_digest(expected, signature):
            raise ValueError("bad signature")
        if int(expires) < (now if now is not None else time.time()):
            raise ValueError("expired")
        self._path(key)
        return key, content_type, int(max_size)

    def write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes | None:
        path = self._path(key)
        return path.read_bytes() if path.is_file() else None

    def head(self, key: str) -> bytes | None:
        data = self.read(key)
        return None if data is None else data[:HEAD_BYTES]

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.write(key, data)

    def get(self, key: str) -> bytes | None:
        return self.read(key)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def mark_removed(self, key: str) -> None:
        self.delete(key)  # nothing to keep locally

    def link(self, key: str, file_name: str, content_type: str, *, now: float | None = None) -> str:
        self._path(key)
        expires = str(int((now if now is not None else time.time()) + LINK_SECONDS))
        query = {
            "ct": content_type,
            "name": file_name,
            "exp": expires,
            "sig": self._sign("get", key, content_type, file_name, expires),
        }
        return f"{self.prefix}/local-files/{key}?{urlencode(query)}"

    def check_link(self, key: str, query: str, *, now: float | None = None) -> bool:
        values = {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}
        try:
            expected = self._sign("get", key, values["ct"], values["name"], values["exp"])
            fresh = int(values["exp"]) >= (now if now is not None else time.time())
        except (KeyError, ValueError):
            return False
        return fresh and hmac.compare_digest(expected, values.get("sig", ""))

    def link_headers(self, query: str) -> tuple[str, str]:
        values = {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}
        return values["ct"], _disposition(values["name"])
