"""Third parties: emailed codes, sessions and their own actions (006 T11; FR-006-20 to 22;
BR-006-08; AC-006-05; plan A12; research R7).

- `POST /public/codes` always answers 202, whoever asks. It sends a 6-digit code only when the
  email is assigned to an action in that tenant, at most 3 per 15 minutes. A new code replaces
  the last one. Codes come from a cryptographic generator, are stored only as an HMAC with a
  server secret, last 10 minutes and allow 5 attempts. The code is sent by email directly from
  here (never through events or logs).
- `POST /public/sessions` checks the code in constant time and returns a session token: the
  tenant id, a dot and 32 random bytes; only its SHA-256 is stored. It lasts 8 hours and
  reaches only actions assigned to that email in that tenant.
- The action routes under `/public/actions` take `Authorization: ThirdParty <token>`. A third
  party may read their actions, start them, add evidence and resolution, submit, and ask for
  an extension when the configuration allows third-party extensions. They never see other
  actions, audits or people.

Every query runs in the tenant's own transaction, so row-level security keeps one tenant's
codes, sessions and actions away from another's.
"""

import hashlib
import hmac
import logging
import secrets
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id
from getaudits_shared.mail import Email
from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_actions.access import path_id, request_id_of
from getaudits_actions.raising import CLOSED, IN_PROGRESS, OPEN, REJECTED, SUBMITTED
from getaudits_actions.routes import evidence as evidence_routes
from getaudits_actions.routes.actions import is_overdue
from getaudits_actions.routes.extensions import request_on
from getaudits_actions.routes.lifecycle import (
    NAMES,
    WORKABLE,
    change,
    in_status,
    missing_for_submit,
    not_archived,
    settings_of,
)
from getaudits_actions.schemas import (
    ActionOut,
    CodeIn,
    EvidenceCreated,
    EvidenceIn,
    EvidenceOut,
    ExtensionIn,
    ExtensionOut,
    LinkOut,
    PriorityOut,
    PublicActionOut,
    ResolutionIn,
    SessionIn,
    SessionOut,
)

log = logging.getLogger("getaudits_actions.public")
router = APIRouter(prefix="/public", tags=["third-party"])

CODE_LIFE = timedelta(minutes=10)
ATTEMPTS = 5
SENDS = 3
SEND_WINDOW = timedelta(minutes=15)
SESSION_LIFE = timedelta(hours=8)
INVALID_CODE = ApiError(
    401, "invalid_code", "The code is wrong or has expired. Ask for a new code if you need one."
)


def _secret(request: Request) -> bytes:
    secret = request.app.state.third_party_secret
    if not secret:
        raise ApiError(503, "third_party_unavailable", "Access for external assignees is off")
    return secret


def code_hash(secret: bytes, tenant_id: str, email: str, code: str) -> str:
    message = f"{tenant_id}:{email}:{code}".encode()
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _tenant(value: str) -> str | None:
    try:
        return normalize_id(value)
    except ValueError:
        return None


def _code_email(code: str) -> tuple[str, str]:
    subject = "Your GetAudits code"
    text = (
        f"Your code is {code}.\n\n"
        "Enter it on the GetAudits assignee page to open the actions assigned to you. "
        "It works once and expires in 10 minutes.\n\n"
        "If you did not ask for a code, you can ignore this email."
    )
    return subject, text


@router.post(
    "/codes",
    status_code=202,
    response_class=Response,
    summary="Email a sign-in code to an assignee; the answer never says whether it was sent",
)
async def send_code(body: CodeIn, request: Request) -> Response:
    secret = _secret(request)
    tenant_id = _tenant(body.tenant_id)
    email = body.email
    now = request.app.state.clock()
    code: str | None = None
    if tenant_id is not None:
        async with tenant_transaction(request.app.state.pool, tenant_id) as cur:
            code = await _issue(cur, secret, tenant_id, email, now)
    mail = request.app.state.mail
    if code is not None and mail is not None:
        subject, text = _code_email(code)
        try:
            mail.send(Email(to=email, subject=subject, text=text, tags={"kind": "access_code"}))
        except Exception:
            # The body holds the code, so only the failure is logged.
            log.exception("sending an access code failed")
    return Response(status_code=202)


async def _issue(
    cur: AsyncCursor, secret: bytes, tenant_id: str, email: str, now: datetime
) -> str | None:
    """A new code for an assigned email within the send limit, or None (nothing to send)."""
    await cur.execute(
        "SELECT 1 FROM actions.action_assignees aa JOIN actions.actions a ON a.id = aa.action_id"
        " WHERE lower(aa.email) = %s AND aa.removed_at IS NULL AND NOT a.archived LIMIT 1",
        (email,),
    )
    if await cur.fetchone() is None:
        return None
    await cur.execute(
        "SELECT count(*) AS n FROM actions.third_party_codes"
        " WHERE lower(email) = %s AND created_at > %s",
        (email, now - SEND_WINDOW),
    )
    if (await cur.fetchone())["n"] >= SENDS:
        return None
    # One live code per email: a new one replaces the last.
    await cur.execute(
        "UPDATE actions.third_party_codes SET used_at = %s"
        " WHERE lower(email) = %s AND used_at IS NULL",
        (now, email),
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    await cur.execute(
        "INSERT INTO actions.third_party_codes (id, tenant_id, email, code_hash, expires_at,"
        " created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            new_id(),
            tenant_id,
            email,
            code_hash(secret, tenant_id, email, code),
            now + CODE_LIFE,
            now,
        ),
    )
    return code


@router.post(
    "/sessions",
    response_model=SessionOut,
    summary="Check the emailed code; returns an 8-hour session for that email's actions",
)
async def start_session(body: SessionIn, request: Request) -> SessionOut:
    secret = _secret(request)
    tenant_id = _tenant(body.tenant_id)
    if tenant_id is None:
        raise INVALID_CODE
    now = request.app.state.clock()
    token: str | None = None
    async with tenant_transaction(request.app.state.pool, tenant_id) as cur:
        await cur.execute(
            "SELECT id, code_hash, attempts, expires_at FROM actions.third_party_codes"
            " WHERE lower(email) = %s AND used_at IS NULL"
            " ORDER BY created_at DESC, id LIMIT 1 FOR UPDATE",
            (body.email,),
        )
        row = await cur.fetchone()
        live = row is not None and row["attempts"] < ATTEMPTS and row["expires_at"] > now
        if live:
            expected = code_hash(secret, tenant_id, body.email, body.code)
            if hmac.compare_digest(expected, row["code_hash"]):
                token = f"{tenant_id}.{secrets.token_urlsafe(32)}"
                await cur.execute(
                    "UPDATE actions.third_party_codes SET used_at = %s WHERE id = %s",
                    (now, row["id"]),
                )
                await cur.execute(
                    "INSERT INTO actions.third_party_sessions (id, tenant_id, email, token_hash,"
                    " expires_at, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
                    (new_id(), tenant_id, body.email, token_hash(token), now + SESSION_LIFE, now),
                )
            else:
                # Kept: the transaction commits, so five wrong tries lock the code.
                await cur.execute(
                    "UPDATE actions.third_party_codes SET attempts = attempts + 1 WHERE id = %s",
                    (row["id"],),
                )
    if token is None:
        raise INVALID_CODE
    return SessionOut(token=token, expires_at=now + SESSION_LIFE)


@dataclass
class ThirdPartyContext:
    """One third-party request: the session's tenant and email, an open tenant transaction.
    It has what the shared action code reads from a staff context (no user id)."""

    cur: AsyncCursor
    tenant_id: str
    email: str
    session_id: str
    request_id: str
    now: datetime
    user_id: None = None

    @property
    def user_name(self) -> str:
        return self.email


def _token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme != "ThirdParty" or not token:
        raise ApiError(401, "invalid_session", "Sign in with the code we email you")
    return token.strip()


async def third_party_context(request: Request) -> AsyncIterator[ThirdPartyContext]:
    token = _token(request)
    tenant_id = _tenant(token.partition(".")[0])
    if tenant_id is None:
        raise ApiError(401, "invalid_session", "Sign in with the code we email you")
    now = request.app.state.clock()
    async with tenant_transaction(request.app.state.pool, tenant_id) as cur:
        await cur.execute(
            "SELECT id, email FROM actions.third_party_sessions"
            " WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > %s",
            (token_hash(token), now),
        )
        row = await cur.fetchone()
        if row is None:
            raise ApiError(401, "invalid_session", "Your session has ended; sign in again")
        yield ThirdPartyContext(
            cur, tenant_id, row["email"].lower(), row["id"], request_id_of(request), now
        )


# `scope="function"`: the transaction commits before the response is sent (#236).
ThirdParty = Annotated[ThirdPartyContext, Depends(third_party_context, scope="function")]


@router.post("/sessions/end", status_code=204, response_class=Response, summary="Sign out")
async def end_session(ctx: ThirdParty) -> Response:
    await ctx.cur.execute(
        "UPDATE actions.third_party_sessions SET revoked_at = %s WHERE id = %s",
        (ctx.now, ctx.session_id),
    )
    return Response(status_code=204)


MINE = sql.SQL(
    "EXISTS (SELECT 1 FROM actions.action_assignees aa WHERE aa.action_id = a.id"
    " AND lower(aa.email) = %(email)s AND aa.removed_at IS NULL) AND NOT a.archived"
)
ONE = sql.SQL("SELECT a.* FROM actions.actions a WHERE a.id = %(id)s AND {mine}{lock}")
TAB = sql.SQL(
    "SELECT a.* FROM actions.actions a WHERE {mine} AND {status}"
    " ORDER BY a.due_at NULLS LAST, a.number"
)


async def mine(ctx: ThirdPartyContext, action_id: str, *, lock: bool = True) -> dict[str, Any]:
    """One of the email's own actions; anything else is 404."""
    await ctx.cur.execute(
        ONE.format(mine=MINE, lock=sql.SQL(" FOR UPDATE" if lock else "")),
        {"id": path_id(action_id), "email": ctx.email},
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Action not found")
    not_archived(row)
    return row


def public_out(row: dict[str, Any], now: datetime) -> PublicActionOut:
    priority = (
        PriorityOut(
            id=row["priority_key"], label=row["priority_label"], color=row["priority_colour"]
        )
        if row["priority_key"]
        else None
    )
    status_names = {
        OPEN: "open",
        IN_PROGRESS: "in_progress",
        SUBMITTED: "submitted",
        REJECTED: "rejected",
        CLOSED: "closed",
    }
    return PublicActionOut(
        id=row["id"],
        number=row["number"],
        title=row["title"],
        description=row["description"],
        status=status_names[row["status"]],
        overdue=is_overdue(row, now),
        priority=priority,
        due_at=row["due_at"],
        time_zone=row["time_zone"],
        company_name=row["company_name"],
        location_name=row["location_name"],
        checklist_name=row["checklist_name"],
        question_text=row["question_text"],
        resolution=row["resolution"],
        rejected_reason=row["rejected_reason"],
    )


def _from(action: ActionOut) -> PublicActionOut:
    return PublicActionOut.model_validate(action.model_dump())


@router.get("/actions", response_model=list[PublicActionOut], summary="My actions (FR-006-18)")
async def my_actions(
    ctx: ThirdParty, tab: Literal["todo", "closed"] = "todo"
) -> list[PublicActionOut]:
    status = sql.SQL("a.status = 5" if tab == "closed" else "a.status <> 5")
    await ctx.cur.execute(TAB.format(mine=MINE, status=status), {"email": ctx.email})
    return [public_out(r, ctx.now) for r in await ctx.cur.fetchall()]


@router.get("/actions/{action_id}", response_model=PublicActionOut, summary="One of my actions")
async def my_action(ctx: ThirdParty, action_id: str) -> PublicActionOut:
    row = await mine(ctx, action_id, lock=False)
    settings = await settings_of(ctx.cur, row)
    out = public_out(row, ctx.now)
    out.evidence_requirements = list(settings.evidence_requirements)
    out.resolution_requirements = list(settings.resolution_requirements)
    out.may_request_extension = (
        settings.allow_extension_requests and settings.allow_third_party_extensions
    )
    return out


@router.post("/actions/{action_id}/start", response_model=PublicActionOut, summary="Start work")
async def start(ctx: ThirdParty, action_id: str) -> PublicActionOut:
    row = await mine(ctx, action_id)
    in_status(row, OPEN, REJECTED)
    return _from(
        await change(
            ctx,
            row,
            "status = %(status)s, started_at = coalesce(started_at, %(now)s)",
            {"status": IN_PROGRESS},
            activity="start",
            event="started",
        )
    )


@router.put("/actions/{action_id}/resolution", response_model=PublicActionOut, summary="Resolution")
async def resolution(ctx: ThirdParty, action_id: str, body: ResolutionIn) -> PublicActionOut:
    row = await mine(ctx, action_id)
    in_status(row, *WORKABLE)
    stored = body.stored()
    return _from(
        await change(
            ctx,
            row,
            "resolution = %(resolution)s",
            {"resolution": Jsonb(stored)},
            activity="resolution",
            event=None,
            after={"resolution": stored},
        )
    )


@router.post("/actions/{action_id}/submit", response_model=PublicActionOut, summary="Submit")
async def submit(ctx: ThirdParty, action_id: str) -> PublicActionOut:
    row = await mine(ctx, action_id)
    in_status(row, *WORKABLE)
    missing = await missing_for_submit(ctx, row)
    if missing:
        raise ApiError(
            422,
            "missing_items",
            "Add before submitting: " + ", ".join(NAMES[m] for m in missing),
            {"missing": missing},
        )
    return _from(
        await change(
            ctx,
            row,
            "status = %(status)s, submitted_at = %(now)s, submitted_by = NULL,"
            " submitted_by_email = %(email)s, submitted_by_name = %(email)s,"
            # A new submission starts with no approval, as the portal submit does (009 T4).
            " approval_status = 'none', approval_id = NULL",
            {"status": SUBMITTED, "email": ctx.email},
            activity="submit",
            event="submitted",
        )
    )


@router.get(
    "/actions/{action_id}/evidence", response_model=list[EvidenceOut], summary="My evidence"
)
async def my_evidence(ctx: ThirdParty, action_id: str) -> list[EvidenceOut]:
    return await evidence_routes.listed(ctx, await mine(ctx, action_id, lock=False))


@router.post(
    "/actions/{action_id}/evidence",
    status_code=201,
    response_model=EvidenceCreated,
    summary="Add a note, or a photo or PDF file: returns the upload form",
)
async def add_evidence(
    ctx: ThirdParty, action_id: str, body: EvidenceIn, request: Request
) -> EvidenceCreated:
    return await evidence_routes.add_to(ctx, await mine(ctx, action_id), body, request)


async def _my_evidence_row(ctx: ThirdPartyContext, evidence_id: str) -> tuple[dict, dict]:
    row = await evidence_routes.evidence_row(ctx, evidence_id)
    try:
        action = await mine(ctx, row["action_id"])
    except ApiError as exc:
        raise ApiError(404, "not_found", "Evidence not found") from exc
    return row, action


@router.post(
    "/evidence/{evidence_id}/complete",
    response_model=EvidenceOut,
    summary="Check an uploaded file by its content and keep it",
)
async def complete_evidence(
    ctx: ThirdParty, evidence_id: str, request: Request
) -> EvidenceOut | JSONResponse:
    row, action = await _my_evidence_row(ctx, evidence_id)
    return await evidence_routes.complete_on(ctx, row, action, request)


@router.get("/evidence/{evidence_id}/link", response_model=LinkOut, summary="A 5-minute link")
async def evidence_link(ctx: ThirdParty, evidence_id: str, request: Request) -> LinkOut:
    row, _ = await _my_evidence_row(ctx, evidence_id)
    return evidence_routes.link_to(row, request)


@router.post(
    "/evidence/{evidence_id}/remove", response_model=EvidenceOut, summary="Remove evidence"
)
async def remove_evidence(ctx: ThirdParty, evidence_id: str, request: Request) -> EvidenceOut:
    row, action = await _my_evidence_row(ctx, evidence_id)
    return await evidence_routes.remove_on(ctx, row, action, request)


@router.post(
    "/actions/{action_id}/extensions",
    status_code=201,
    response_model=ExtensionOut,
    summary="Ask for a later due date, when the configuration allows it for third parties",
)
async def request_extension(ctx: ThirdParty, action_id: str, body: ExtensionIn) -> ExtensionOut:
    return await request_on(ctx, await mine(ctx, action_id), body, third_party=True)
