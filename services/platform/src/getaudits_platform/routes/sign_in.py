"""Sign-in before a token exists (feature 009 T29; FR-009-35, 36; AC-009-13; plan A17).

- `GET /sign-in/{tenantCode}`: which methods the sign-in page at the tenant's address shows.
- `POST /sign-in/code`: send a six digit code by SMS to a verified mobile number in the tenant.
- `POST /sign-in/code/answer`: check the code; a right one becomes a one-time proof that answers
  Cognito's custom challenge, and the tokens come back to the browser.
- `POST /sign-in/password` (013 T9): GetAudits' own email and password sign-in. The platform
  checks the password with Cognito's admin flow and returns the tokens, or, for an invited
  person's temporary password, a session for `POST /sign-in/password/new`, which sets their own.
  A wrong email and a wrong password answer the same.

- `POST /sign-in/password/code` (031): the authenticator code of a person with a second step. Until
  it is right there are no tokens. A mobile code alone does not sign in someone who has a second
  step or whose organisation asks for one.
- `POST /sign-in/refresh`: new tokens for the session, so a page refresh or a new tab stays signed
  in. The refresh token travels only in a cookie page scripts cannot read (`SESSION_COOKIE`), set
  by each sign-in above; the browser keeps the other tokens in memory.
- `POST /sign-in/end`: sign out: the refresh token is revoked and the cookie removed.

No token is needed, so these routes say nothing about who has an account: asking for a code for
a number nobody has verified, or for a number past its five codes this hour, answers like any
other and only sends nothing (CodeAnt on #423). Every answer counts
towards the code's five, so a wrong answer is committed before it is refused.
"""

import asyncio
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Path, Request, Response
from getaudits_shared.auth import current_claims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from psycopg.rows import dict_row
from pydantic import Field

from getaudits_platform import mobile_codes, second_step, sessions, sign_in_limits
from getaudits_platform.context import ACTIVE, ARCHIVED
from getaudits_platform.identity import (
    IdentityError,
    PasswordChallenge,
    SecondStepChallenge,
    Tokens,
)
from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.sms import SmsError
from getaudits_platform.staff import staff_role

log = logging.getLogger(__name__)
router = APIRouter(tags=["sign-in"])

# Host only, over HTTPS, never sent from another site, and sent only to these routes. It has no
# lifetime, so it ends with the browser; the host ends it sooner when nobody is active.
SESSION_COOKIE = "ga_session"
SESSION_PATH = "/api/platform/sign-in"

TenantCode = Annotated[str, Path(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]


class SignInMethods(ApiModel):
    password_sign_in: bool
    mobile_sign_in: bool


class CodeRequest(ApiModel):
    tenant_code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    mobile_country_code: str = Field(pattern=r"^\+[0-9]{1,4}$")
    phone: str = Field(pattern=r"^[0-9 ]{4,20}$")


class CodeAnswer(CodeRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class SignInTokens(ApiModel):
    """A new session's tokens. The refresh token travels only in the session cookie, which page
    scripts cannot read; its field stays in the contract, always empty (#650)."""

    id_token: str
    access_token: str
    refresh_token: str = Field(
        default="",
        description="Always empty: the refresh token is only in the session cookie.",
        json_schema_extra={"deprecated": True},
    )
    expires_in: int


class SessionTokens(ApiModel):
    """A renewed session's tokens. The refresh token stays in its cookie."""

    id_token: str
    access_token: str
    expires_in: int


class PasswordSignIn(ApiModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1, max_length=256)
    staff: bool = Field(default=False, description="From GetAudits' own staff sign-in page.")


class NewPassword(ApiModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    session: str = Field(min_length=1, max_length=4096)
    new_password: str = Field(min_length=1, max_length=256)


class PasswordSignInResult(ApiModel):
    """The tokens, a session to set a new password with (an invited person's first sign-in), or a
    session to answer with the authenticator code (031)."""

    tokens: SignInTokens | None = None
    new_password_session: str | None = None
    second_step_session: str | None = None


class SecondStepAnswer(ApiModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    session: str = Field(min_length=1, max_length=4096)
    code: str = Field(pattern=r"^[0-9]{6}$")


async def _tenant(request: Request, code: str) -> dict[str, Any]:
    """The tenant and its switches by code, read through `platform.sign_in_tenant` (no tenant
    is set yet); 404 when there is no active tenant with that code."""
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            "SELECT tenant_id, password_sign_in, mobile_sign_in FROM platform.sign_in_tenant(%s)",
            (code,),
        )
        row = await cur.fetchone()
    if row is None:
        raise ApiError(404, "tenant_not_found", "No organisation has this sign-in address")
    return row


def _mobile_on(request: Request, tenant: dict[str, Any]) -> bool:
    return bool(tenant["mobile_sign_in"]) and request.app.state.sms is not None


async def _user_with_number(cur: Any, country_code: str, phone: str) -> dict[str, Any] | None:
    """The active user in this tenant who verified this number, if any."""
    await cur.execute(
        "SELECT id, email, auth_subject, is_owner, licence_type, second_step_at,"
        " (SELECT g.second_step_rule FROM platform.governance_settings g) AS second_step_rule,"
        " EXISTS (SELECT 1 FROM platform.staff_members m"
        " WHERE m.user_id = users.id AND m.status = 1) AS is_staff"
        " FROM platform.users"
        " WHERE mobile_verified_at IS NOT NULL AND status = %s AND mobile_country_code = %s"
        " AND regexp_replace(phone, '[^0-9]', '', 'g') = %s"
        " AND (licence_expires_at IS NULL OR licence_expires_at > now())"
        " ORDER BY mobile_verified_at DESC LIMIT 1",
        (ACTIVE, country_code, "".join(ch for ch in phone if ch.isdigit())),
    )
    return await cur.fetchone()


@router.get(
    "/sign-in/{tenant_code}",
    response_model=SignInMethods,
    response_model_by_alias=True,
    summary="Sign-in methods at a tenant's address (FR-009-35); no token needed",
)
async def sign_in_methods(request: Request, tenant_code: TenantCode) -> SignInMethods:
    await sign_in_limits.check(request, "address")
    try:
        tenant = await _tenant(request, tenant_code)
    except ApiError as exc:
        if exc.status == 404:
            await sign_in_limits.failed(request, "address")
        raise
    return SignInMethods(
        password_sign_in=bool(tenant["password_sign_in"]),
        mobile_sign_in=_mobile_on(request, tenant),
    )


@router.post(
    "/sign-in/code",
    status_code=202,
    response_class=Response,
    summary="Send a sign-in code by SMS (FR-009-36); no token needed",
)
async def send_sign_in_code(request: Request, body: CodeRequest) -> Response:
    # Every request counts, whether or not the number is known: the answer must not tell.
    await sign_in_limits.check(request, "code")
    await sign_in_limits.failed(request, "code")
    tenant = await _tenant(request, body.tenant_code)
    if not _mobile_on(request, tenant):
        raise ApiError(409, "mobile_sign_in_off", "This organisation does not sign in by mobile")
    number = mobile_codes.e164(body.mobile_country_code, body.phone)
    if number is None:
        raise ApiError(422, "invalid_phone", "Enter a full mobile number")
    async with tenant_transaction(request.app.state.pool, tenant["tenant_id"]) as cur:
        user = await _user_with_number(cur, body.mobile_country_code, body.phone)
        if user is None:
            # Nothing is sent, and the answer is the same as when a code is sent.
            return Response(status_code=202)
        try:
            code = await mobile_codes.issue(
                cur,
                tenant_id=tenant["tenant_id"],
                user_id=user["id"],
                purpose="sign_in",
                phone=number,
            )
        except mobile_codes.TooManyCodesError:
            log.info("a sign-in code was not sent: the number had its codes this hour")
            return Response(status_code=202)
        try:
            await asyncio.to_thread(
                request.app.state.sms.send, phone=number, message=sign_in_message(code)
            )
        except SmsError as exc:
            log.exception("a sign-in code could not be sent")
            raise ApiError(
                503, "sms_unavailable", "The code could not be sent. Try again."
            ) from exc
    return Response(status_code=202)


def sign_in_message(code: str) -> str:
    """The text the DLT template registers (runbook, T31); change both together."""
    return f"{code} is your GetAudits sign-in code. It expires in 5 minutes."


@router.post(
    "/sign-in/code/answer",
    response_model=SignInTokens,
    response_model_by_alias=True,
    summary="Answer a sign-in code and get tokens (FR-009-36, AC-009-13); no token needed",
)
async def answer_sign_in_code(
    request: Request, response: Response, body: CodeAnswer
) -> SignInTokens:
    await sign_in_limits.check(request, "password")
    tenant = await _tenant(request, body.tenant_code)
    if not _mobile_on(request, tenant):
        raise ApiError(409, "mobile_sign_in_off", "This organisation does not sign in by mobile")
    identity = request.app.state.identity
    if identity is None:
        raise ApiError(503, "identity_unavailable", "Sign-in is not available now")
    proof = None
    async with tenant_transaction(request.app.state.pool, tenant["tenant_id"]) as cur:
        user = await _user_with_number(cur, body.mobile_country_code, body.phone)
        if user is not None:
            proof = await mobile_codes.prove(
                cur, tenant_id=tenant["tenant_id"], user_id=user["id"], answer=body.code
            )
    # Refused only now, after the answer was counted.
    if user is None or proof is None:
        await sign_in_limits.failed(request, "password")
        raise ApiError(401, "code_wrong", "The code is wrong or has expired")
    # FR-031-11, said only to someone who holds the phone.
    if user["second_step_at"] or second_step.covers(user["second_step_rule"], user):
        raise ApiError(
            403, "second_step_password", "Sign in with your email, password and second step"
        )
    try:
        tokens = await asyncio.to_thread(
            identity.sign_in_with_proof,
            email=user["email"],
            subject=user["auth_subject"],
            proof=proof,
            client_id=getattr(request.app.state.settings, "cognito_client_id", ""),
        )
    except IdentityError as exc:
        if exc.code == "identity_refused":
            raise ApiError(401, "code_wrong", "The code is wrong or has expired") from exc
        raise ApiError(503, "identity_unavailable", "Sign-in is not available now") from exc
    return _signed_in(response, tokens)


def _keep_session(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        refresh_token,
        path=SESSION_PATH,
        secure=True,
        httponly=True,
        samesite="strict",
    )


def _signed_in(response: Response, tokens: Tokens) -> SignInTokens:
    """Puts the refresh token in the cookie and answers with the others."""
    _keep_session(response, tokens.refresh_token)
    response.headers["Cache-Control"] = "no-store"
    return SignInTokens(
        id_token=tokens.id_token, access_token=tokens.access_token, expires_in=tokens.expires_in
    )


def _client_id(request: Request) -> str:
    return getattr(request.app.state.settings, "cognito_client_id", "")


def _identity(request: Request) -> Any:
    identity = request.app.state.identity
    if identity is None:
        raise ApiError(503, "identity_unavailable", "Sign-in is not available now")
    return identity


def _refused(exc: IdentityError) -> ApiError:
    if exc.code == "identity_refused":
        return ApiError(401, "sign_in_wrong", "The email or password is wrong")
    if exc.code == "identity_blocked":
        # The pre-authentication trigger's own words (organisation rules, lockout, expiry).
        return ApiError(403, "sign_in_blocked", str(exc))
    if exc.code == "identity_reset_required":
        return ApiError(
            403, "password_reset_required", "Your password must be reset. Use Forgot password."
        )
    if exc.code == "identity_weak_password":
        return ApiError(
            422, "password_weak", "Choose a longer password with letters, numbers and symbols"
        )
    if exc.code == "identity_busy":
        return ApiError(429, "sign_in_busy", "Too many attempts. Wait a minute and try again.")
    return ApiError(503, "identity_unavailable", "Sign-in is not available now")


async def _is_staff(request: Request, email: str) -> bool:
    home = request.app.state.staff_tenant
    if not home:
        return False
    try:
        tenant = await _tenant(request, home)
    except ApiError:
        return False
    async with tenant_transaction(request.app.state.pool, tenant["tenant_id"]) as cur:
        await cur.execute(
            "SELECT id, is_owner FROM platform.users WHERE lower(email) = %s AND status <> %s",
            (email, ARCHIVED),
        )
        user = await cur.fetchone()
        return user is not None and await staff_role(cur, home, user, home) is not None


@router.post(
    "/sign-in/password",
    response_model=PasswordSignInResult,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Sign in with email and password (013 T9); no token needed",
)
async def sign_in_with_password(
    request: Request, response: Response, body: PasswordSignIn
) -> PasswordSignInResult:
    identity = _identity(request)
    await sign_in_limits.check(request, "password")
    email = body.email.strip().lower()
    # FR-033-13: on the staff page, someone who is not staff gets the wrong password answer,
    # whatever the sign-in service said about them.
    turned_away = body.staff and not await _is_staff(request, email)
    try:
        result = await asyncio.to_thread(
            identity.sign_in_with_password,
            email=email,
            password=body.password,
            client_id=_client_id(request),
        )
    except IdentityError as exc:
        if exc.code == "identity_refused" or turned_away:
            await sign_in_limits.failed(request, "password")
        if turned_away:
            exc = IdentityError("identity_refused", "not staff")
        raise _refused(exc) from exc
    if turned_away:
        await sign_in_limits.failed(request, "password")
        if isinstance(result, Tokens):
            await _revoke(request, result.refresh_token)
        raise _refused(IdentityError("identity_refused", "not staff"))
    if isinstance(result, PasswordChallenge):
        return PasswordSignInResult(new_password_session=result.session)
    if isinstance(result, SecondStepChallenge):
        return PasswordSignInResult(second_step_session=result.session)
    return PasswordSignInResult(tokens=_signed_in(response, result))


@router.post(
    "/sign-in/password/code",
    response_model=SignInTokens,
    response_model_by_alias=True,
    summary="Answer with the authenticator code and get tokens (FR-031-08); no token needed",
)
async def answer_second_step(
    request: Request, response: Response, body: SecondStepAnswer
) -> SignInTokens:
    identity = _identity(request)
    await sign_in_limits.check(request, "password")
    try:
        tokens = await asyncio.to_thread(
            identity.answer_second_step,
            email=body.email.strip().lower(),
            session=body.session,
            code=body.code,
            client_id=_client_id(request),
        )
    except IdentityError as exc:
        if exc.code == "identity_code_wrong":
            await sign_in_limits.failed(request, "password")
            raise ApiError(401, "code_wrong", "The code is wrong. Try the next one.") from exc
        if exc.code == "identity_refused":
            await sign_in_limits.failed(request, "password")
            raise ApiError(
                401, "sign_in_expired", "This sign-in has expired. Start again."
            ) from exc
        raise _refused(exc) from exc
    return _signed_in(response, tokens)


@router.post(
    "/sign-in/password/new",
    response_model=SignInTokens,
    response_model_by_alias=True,
    summary="Choose your own password at first sign-in and get tokens (013 T9); no token needed",
)
async def set_new_password(request: Request, response: Response, body: NewPassword) -> SignInTokens:
    identity = _identity(request)
    try:
        tokens = await asyncio.to_thread(
            identity.set_new_password,
            email=body.email.strip().lower(),
            session=body.session,
            proposed=body.new_password,
            client_id=_client_id(request),
        )
    except IdentityError as exc:
        if exc.code == "identity_refused":
            raise ApiError(
                401, "sign_in_expired", "This sign-in has expired. Start again."
            ) from exc
        raise _refused(exc) from exc
    return _signed_in(response, tokens)


async def _session_usable(request: Request, access_token: str) -> bool:
    """FR-031-05, 06: False once somebody ended the session or it passed the longest time."""
    ids = sessions.ids_in(access_token)
    if ids is None or request.app.state.pool is None:
        return True
    async with tenant_transaction(request.app.state.pool, ids[0]) as cur:
        return await sessions.usable(cur, ids[1])


async def _mark_signed_out(request: Request) -> None:
    """Signing out leaves the list of who is signed in, when the page still holds its token."""
    try:
        claims = current_claims(request)
    except ApiError:
        return
    if not claims.origin_jti or request.app.state.pool is None:
        return
    async with tenant_transaction(request.app.state.pool, claims.tenant_id) as cur:
        await cur.execute(
            "UPDATE platform.user_sessions SET ended_at = now(), ended_by = user_id,"
            " end_reason = 'signed_out' WHERE origin_jti = %s AND ended_at IS NULL",
            (claims.origin_jti,),
        )


async def _revoke(request: Request, refresh_token: str) -> None:
    try:
        await asyncio.to_thread(
            _identity(request).end_session,
            refresh_token=refresh_token,
            client_id=_client_id(request),
        )
    except (IdentityError, ApiError):
        # The browser forgets the session either way.
        log.warning("a session could not be ended at the sign-in service")


@router.post(
    "/sign-in/refresh",
    response_model=SessionTokens,
    response_model_by_alias=True,
    summary="New tokens for the session in the cookie, so a page refresh stays signed in",
)
async def refresh_session(request: Request, response: Response) -> SessionTokens:
    held = request.cookies.get(SESSION_COOKIE)
    if not held:
        raise ApiError(401, "signed_out", "Sign in to continue")
    identity = _identity(request)
    try:
        tokens = await asyncio.to_thread(
            identity.refresh, refresh_token=held, client_id=_client_id(request)
        )
    except IdentityError as exc:
        if exc.code in ("identity_refused", "identity_not_found"):
            raise ApiError(401, "signed_out", "Sign in to continue") from exc
        raise _refused(exc) from exc
    if not await _session_usable(request, tokens.access_token):
        await _revoke(request, tokens.refresh_token)
        raise sessions.signed_out()
    response.headers["Cache-Control"] = "no-store"
    if tokens.refresh_token != held:
        _keep_session(response, tokens.refresh_token)
    return SessionTokens(
        id_token=tokens.id_token, access_token=tokens.access_token, expires_in=tokens.expires_in
    )


@router.post(
    "/sign-in/end",
    status_code=204,
    response_class=Response,
    summary="Sign out: end the session in the cookie",
)
async def end_session(request: Request) -> Response:
    held = request.cookies.get(SESSION_COOKIE)
    await _mark_signed_out(request)
    if held:
        await _revoke(request, held)
    out = Response(status_code=204)
    out.delete_cookie(
        SESSION_COOKIE, path=SESSION_PATH, secure=True, httponly=True, samesite="strict"
    )
    return out
