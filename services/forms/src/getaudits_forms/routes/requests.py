"""Template requests (feature 008 T3; plan A4, A5, FR-008-06, 07, BR-008-03, 04, AC-008-05 to 07).

"Build it for me" sends one file and notes; "Request a template" sends an industry, a name and
notes. The browser uploads the file straight to the private requests bucket with a presigned
form for a key under the tenant's own prefix; the request then names that key, and the service
checks the file's first bytes against the type it claimed before keeping it. Each request gets a
reference `REQ-` plus a 6 digit number counted per tenant, shows on My requests and is emailed to
GetAudits support when a support address is set. At most 10 requests are open per tenant.
"""

import logging
import re
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.blobs import MAX_SIZE, BlobStore, allowed
from getaudits_shared.errors import ApiError
from getaudits_shared.filecheck import stored_refusal
from getaudits_shared.ids import new_id
from getaudits_shared.mail import Email, EmailTransport
from getaudits_shared.pagination import Page, PageParams
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

from getaudits_forms.access import CREATE, Context, FormsContext, path_id
from getaudits_forms.library_files import INDUSTRIES

router = APIRouter(prefix="/library/requests", tags=["requests"])
log = logging.getLogger("getaudits_forms.requests")

OPEN_LIMIT = 10
OPEN = ("received", "in_progress")
Status = Literal["received", "in_progress", "done", "declined"]
STATUS_LABELS = {
    "received": "Received",
    "in_progress": "In progress",
    "done": "Done",
    "declined": "Declined",
}
_EMAIL = re.compile(r"^[^@\s<>,;]{1,64}@[^@\s<>,;]{1,255}\.[^@\s<>,;.]{2,}$")


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


FileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class UploadIn(_Camel):
    file_name: FileName
    content_type: str
    size: Annotated[int, Field(ge=1)]


class UploadOut(_Camel):
    key: str
    upload: dict[str, Any]


class FileIn(UploadIn):
    key: Annotated[str, StringConstraints(max_length=200)]


class RequestIn(_Camel):
    kind: Literal["build", "template"]
    notes: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    industry: str | None = None
    name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
    file: FileIn | None = None
    # Where support replies about the request; the screen fills in the person's own address.
    contact_email: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)] | None
    ) = None

    @model_validator(mode="after")
    def _shape(self) -> "RequestIn":
        if self.kind == "build":
            if self.file is None:
                raise ValueError("Build it for me needs a file")
            if self.industry is not None or self.name is not None:
                raise ValueError("Build it for me takes a file and notes only")
        else:
            if self.file is not None:
                raise ValueError("A template request has no file")
            if self.industry not in INDUSTRIES:
                raise ValueError("Choose one of the library's industries")
            if self.name is None:
                raise ValueError("A template request needs a name")
        if self.contact_email is not None and not _EMAIL.match(self.contact_email):
            raise ValueError("Enter a valid email address")
        return self


class RequestOut(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: str
    reference: str
    kind: str
    status: Status
    status_label: str
    industry: str | None
    name: str | None
    notes: str
    reply: str | None
    file_name: str | None
    requester_name: str
    created_at: datetime
    updated_at: datetime


class LinkOut(BaseModel):
    url: str


def reference(number: int) -> str:
    return f"REQ-{number:06d}"


def request_out(row: dict[str, Any]) -> RequestOut:
    return RequestOut(
        **{k: row[k] for k in RequestOut.model_fields if k in row},
        reference=reference(row["number"]),
        status_label=STATUS_LABELS[row["status"]],
    )


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "files_unavailable", "File uploads are not available right now")
    return store


def _check_file(content_type: str, size: int) -> None:
    if not allowed("request", content_type):
        raise ApiError(
            422,
            "unsupported_file",
            "Send a PDF, Word, Excel, CSV, JPEG or PNG file",
            {"contentType": content_type},
        )
    if size > MAX_SIZE:
        raise ApiError(422, "file_too_large", "The file must be 10 MB or smaller")


@router.post("/upload-url", response_model=UploadOut, response_model_by_alias=True)
async def upload_url(ctx: Context, body: UploadIn, request: Request) -> UploadOut:
    """A presigned upload for one file under the tenant's own prefix, checked before it is sent:
    a file over 10 MB or of another type is refused here (FR-008-06, AC-008-05)."""
    ctx.require(CREATE)
    _check_file(body.content_type, body.size)
    store = _store(request)
    key = f"{ctx.tenant_id}/requests/{new_id()}"
    return UploadOut(key=key, upload=store.upload_form(key, body.content_type, MAX_SIZE))


async def _log(ctx: FormsContext, action: str, row: dict[str, Any]) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type="template_request",
        entity_id=row["id"],
        before=None,
        after={"reference": reference(row["number"]), "kind": row["kind"], "status": row["status"]},
        request_id=ctx.request_id,
        schema="forms",
    )


def _support_lines(row: dict[str, Any], tenant_id: str) -> list[str]:
    lines = [
        f"Reference: {reference(row['number'])}",
        f"Tenant: {tenant_id}",
        f"Kind: {'Build it for me' if row['kind'] == 'build' else 'Request a template'}",
        f"From: {row['requester_name']}"
        + (f" <{row['requester_email']}>" if row["requester_email"] else ""),
    ]
    if row["kind"] == "template":
        lines += [f"Industry: {INDUSTRIES[row['industry']]}", f"Name: {row['name']}"]
    else:
        lines.append(f"File: {row['file_name']} ({row['content_type']}, {row['size']} bytes)")
    lines += ["", "Notes:", row["notes"]]
    return lines


@router.post("", status_code=201, response_model=RequestOut, response_model_by_alias=True)
async def create_request(
    ctx: Context, body: RequestIn, request: Request, background: BackgroundTasks
) -> RequestOut:
    """Save a request, email GetAudits support and return it with its reference."""
    ctx.require(CREATE)
    file = body.file
    if file is not None:
        _check_file(file.content_type, file.size)
        if not re.fullmatch(rf"{ctx.tenant_id}/requests/[0-9a-f]{{32}}", file.key):
            raise ApiError(422, "bad_file_key", "The file was not uploaded for this request")
        store = _store(request)
        head = store.head(file.key)
        if not head:
            raise ApiError(409, "upload_missing", "The file has not been uploaded yet")
        refused = stored_refusal(store, file.key, file.content_type)
        if refused:
            store.delete(file.key)
            raise ApiError(
                422,
                refused.code,
                refused.message,
                {"contentType": file.content_type},
            )
    # The counter row is locked until commit, so requests from one tenant are counted in turn
    # and the open limit cannot be passed by sending two at once (BR-008-04).
    await ctx.cur.execute(
        "INSERT INTO forms.request_counters (tenant_id, last) VALUES (%s, 1)"
        " ON CONFLICT (tenant_id) DO UPDATE SET last = forms.request_counters.last + 1"
        " RETURNING last",
        (ctx.tenant_id,),
    )
    number = (await ctx.cur.fetchone())["last"]
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM forms.template_requests WHERE status = ANY(%s)", (list(OPEN),)
    )
    if (await ctx.cur.fetchone())["n"] >= OPEN_LIMIT:
        raise ApiError(
            422,
            "too_many_open_requests",
            f"You can have at most {OPEN_LIMIT} open requests. Wait for one to be done or"
            " declined before sending another.",
        )
    await ctx.cur.execute(
        "INSERT INTO forms.template_requests (id, tenant_id, number, kind, industry, name, notes,"
        " file_name, content_type, size, storage_key, requested_by, requester_name,"
        " requester_email) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        " RETURNING *",
        (
            new_id(),
            ctx.tenant_id,
            number,
            body.kind,
            body.industry,
            body.name,
            body.notes,
            file.file_name if file else None,
            file.content_type if file else None,
            file.size if file else None,
            file.key if file else None,
            ctx.user_id,
            ctx.grant.user_name,
            body.contact_email,
        ),
    )
    row = await ctx.cur.fetchone()
    await _log(ctx, "request_create", row)
    # After the response: the tenant transaction has committed by then, so support is never
    # emailed about a request that was rolled back (CodeAnt on #375).
    background.add_task(_notify_support, request, dict(row), ctx.tenant_id)
    return request_out(row)


def _notify_support(request: Request, row: dict[str, Any], tenant_id: str) -> None:
    """Email support when a support address and a mail transport are set (plan A5)."""
    mail: EmailTransport | None = request.app.state.mail
    address: str | None = request.app.state.support_email
    if mail is None or not address:
        return
    try:
        mail.send(
            Email(
                to=address,
                subject=f"GetAudits template request {reference(row['number'])}",
                text="\n".join(_support_lines(row, tenant_id)),
                tags={"kind": "template_request"},
            )
        )
    except Exception:
        # The request is saved and shows on My requests; support can find it with the command.
        log.exception("support email for %s was not sent", reference(row["number"]))


@router.get("", response_model=Page[RequestOut], response_model_by_alias=True)
async def list_requests(ctx: Context, q: Annotated[PageParams, Query()]) -> Page[RequestOut]:
    """My requests: the tenant's requests, newest first (FR-008-06)."""
    ctx.require(CREATE)
    await ctx.cur.execute("SELECT count(*) AS n FROM forms.template_requests")
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        "SELECT * FROM forms.template_requests ORDER BY created_at DESC, number DESC"
        " LIMIT %s OFFSET %s",
        (q.size, (q.page - 1) * q.size),
    )
    return Page.build([request_out(r) for r in await ctx.cur.fetchall()], total, q)


@router.get("/{request_id}/file", response_model=LinkOut)
async def request_file(ctx: Context, request_id: str, request: Request) -> LinkOut:
    """A 5 minute link to the request's file (BR-008-03)."""
    ctx.require(CREATE)
    await ctx.cur.execute(
        "SELECT * FROM forms.template_requests WHERE id = %s", (path_id(request_id),)
    )
    row = await ctx.cur.fetchone()
    if row is None or row["storage_key"] is None:
        raise ApiError(404, "not_found", "Request file not found")
    store = _store(request)
    return LinkOut(url=store.link(row["storage_key"], row["file_name"], row["content_type"]))
