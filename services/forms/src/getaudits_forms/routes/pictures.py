"""Question reference pictures (019 T3; FR-019-03, 04; BR-019-03; plan A3, A4).

The builder asks for a presigned upload under `<tenant>/question-pictures/<checklist>/<id>` and
saves that key on the question; it reads the picture back through a short-lived link. Pictures
live in the forms bucket beside template request files and are never public. A file whose first
bytes are not a JPEG, PNG or WebP picture gets no link.
"""

import re
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from getaudits_shared.blobs import MAX_SIZE, BlobStore, sniff
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from getaudits_forms.access import EDIT, VIEW, Context, path_id
from getaudits_forms.routes.checklists import locked_checklist

router = APIRouter(prefix="/checklists/{checklist_id}/pictures", tags=["pictures"])

PictureType = Literal["image/png", "image/jpeg", "image/webp"]
PICTURE_TYPES = frozenset(PictureType.__args__)
_ID = re.compile(r"^[0-9a-f]{32}$")


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class PictureUploadIn(_Camel):
    file_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    content_type: str
    size: Annotated[int, Field(ge=1)]


class PictureUploadOut(_Camel):
    key: str
    upload: dict[str, Any]


class PictureLinkOut(_Camel):
    url: str


def picture_key(tenant_id: str, checklist_id: str, picture_id: str) -> str:
    return f"{tenant_id}/question-pictures/{checklist_id}/{picture_id}"


def own_picture(tenant_id: str, key: object) -> bool:
    """True when `key` is a question picture under the tenant's own prefix (BR-019-03)."""
    return isinstance(key, str) and bool(
        re.fullmatch(
            rf"{re.escape(tenant_id)}/question-pictures/[0-9a-f]{{32}}/[0-9a-f]{{32}}", key
        )
    )


def picture_link(store: BlobStore, key: str) -> str | None:
    """A short-lived read link, or None when the file is missing or not a picture."""
    head = store.head(key)
    content_type = sniff(head) if head else None
    if content_type not in PICTURE_TYPES:
        return None
    return store.link(key, "picture", content_type)


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "files_unavailable", "Picture uploads are not available right now")
    return store


@router.post("", response_model=PictureUploadOut, response_model_by_alias=True)
async def picture_upload(
    ctx: Context, checklist_id: str, body: PictureUploadIn, request: Request
) -> PictureUploadOut:
    """A presigned upload for one picture of this checklist, checked before it is sent."""
    cid = path_id(checklist_id)
    ctx.require(EDIT)
    await ctx.require_checklist(EDIT, cid)
    await locked_checklist(ctx, cid)
    if body.content_type not in PICTURE_TYPES:
        raise ApiError(
            422,
            "unsupported_file",
            "Send a JPEG, PNG or WebP picture",
            {"contentType": body.content_type},
        )
    if body.size > MAX_SIZE:
        raise ApiError(422, "file_too_large", "The picture must be 10 MB or smaller")
    key = picture_key(ctx.tenant_id, cid, new_id())
    return PictureUploadOut(
        key=key, upload=_store(request).upload_form(key, body.content_type, MAX_SIZE)
    )


@router.get("/{picture_id}", response_model=PictureLinkOut, response_model_by_alias=True)
async def picture_read(
    ctx: Context, checklist_id: str, picture_id: str, request: Request
) -> PictureLinkOut:
    """A short-lived link to show the picture in the builder."""
    cid = path_id(checklist_id)
    ctx.require(VIEW)
    await ctx.require_checklist(VIEW, cid)
    if not _ID.match(picture_id):
        raise ApiError(422, "invalid_id", "That is not a picture id")
    await locked_checklist(ctx, cid)  # 404 for another tenant's checklist (row-level security)
    url = picture_link(_store(request), picture_key(ctx.tenant_id, cid, picture_id))
    if url is None:
        raise ApiError(404, "not_found", "Picture not found")
    return PictureLinkOut(url=url)
