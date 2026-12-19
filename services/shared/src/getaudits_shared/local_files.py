"""Upload and download routes for `LocalBlobStore` (local runs and tests only, never in AWS).

A service includes `local_router` under its API prefix only when its blob store is a
`LocalBlobStore`: the browser posts the upload form the store signed, and reads files back
through links the store signed (005 T9, moved here in 006 T8 so audits and actions share it).
"""

from email.parser import BytesParser
from email.policy import HTTP

from fastapi import APIRouter, Request, Response

from getaudits_shared.blobs import LocalBlobStore
from getaudits_shared.errors import ApiError

local_router = APIRouter(tags=["local-files"], include_in_schema=False)


def _multipart(content_type: str, body: bytes) -> tuple[dict[str, str], bytes | None, str]:
    """Form fields, the file's bytes and the file's declared type, from a multipart body."""
    message = BytesParser(policy=HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body
    )
    if not message.is_multipart():
        raise ValueError("not multipart")
    fields: dict[str, str] = {}
    data: bytes | None = None
    file_type = ""
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if part.get_filename() is not None:
            data, file_type = payload, part.get_content_type()
        elif name:
            fields[str(name)] = payload.decode()
    return fields, data, file_type


@local_router.post("/local-files/upload", status_code=204)
async def local_upload(request: Request) -> Response:
    store: LocalBlobStore = request.app.state.blobs
    try:
        fields, data, file_type = _multipart(
            request.headers.get("content-type", ""), await request.body()
        )
    except ValueError as exc:
        raise ApiError(400, "bad_upload", "Send the file as multipart form data") from exc
    try:
        key, content_type, max_size = store.check_upload(fields)
    except ValueError as exc:
        raise ApiError(403, "forbidden", "The upload form is not valid") from exc
    if not data or len(data) > max_size or file_type != content_type:
        raise ApiError(400, "bad_upload", "The file is empty, too big or of another type")
    store.write(key, data)
    return Response(status_code=204)


@local_router.get("/local-files/{key:path}")
async def local_download(key: str, request: Request) -> Response:
    store: LocalBlobStore = request.app.state.blobs
    query = request.url.query
    try:
        data = store.read(key) if store.check_link(key, query) else None
    except ValueError:
        data = None
    if data is None:
        raise ApiError(403, "forbidden", "The link is not valid")
    content_type, disposition = store.link_headers(query)
    return Response(
        content=data,
        media_type=content_type,
        headers={"content-disposition": disposition, "cache-control": "private, no-store"},
    )
