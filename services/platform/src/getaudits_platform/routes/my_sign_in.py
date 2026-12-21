"""A signed-in person's own sign-in details (feature 009 T29; FR-009-36, 37; plan A17).

- `POST /me/mobile/code` sends a code to the mobile number on their profile.
- `POST /me/mobile/verify` checks it; a verified number can sign in by code. One number signs in
  one person per tenant, so a number another active user verified is refused.
- `POST /me/password` changes their password with Cognito, which checks the current one, and
  restarts the expiry clock.

A wrong code is counted before it is refused, so these routes leave the request's transaction
before raising.
"""

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from pydantic import Field

from getaudits_platform import mobile_codes
from getaudits_platform.context import ACTIVE, request_context
from getaudits_platform.identity import IdentityError
from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.sms import SmsError

log = logging.getLogger(__name__)
router = APIRouter(tags=["me"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]


class MobileCode(ApiModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordChange(ApiModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


def verify_message(code: str) -> str:
    """The text the DLT template registers (runbook, T31); change both together."""
    return f"{code} is your GetAudits code to verify this mobile number. It expires in 5 minutes."


@router.post(
    "/me/mobile/code",
    status_code=202,
    response_class=Response,
    summary="Send a code to verify the mobile number on my profile (FR-009-36)",
)
async def send_verify_code(request: Request, claims: ClaimsDep) -> Response:
    sms = request.app.state.sms
    if sms is None:
        raise ApiError(503, "sms_unavailable", "Text messages are not set up")
    async with request_context(request, claims) as ctx:
        number = mobile_codes.e164(ctx.user["mobile_country_code"], ctx.user["phone"])
        if number is None:
            raise ApiError(409, "no_mobile", "Add a mobile number to your profile first")
        try:
            code = await mobile_codes.issue(
                ctx.cur,
                tenant_id=ctx.tenant_id,
                user_id=ctx.user["id"],
                purpose="verify",
                phone=number,
            )
        except mobile_codes.TooManyCodesError as exc:
            raise ApiError(
                429, "too_many_codes", "Too many codes for this number. Try again in an hour."
            ) from exc
        try:
            await asyncio.to_thread(
                sms.send, phone=number, message=verify_message(code), kind="verify"
            )
        except SmsError as exc:
            log.exception("a verification code could not be sent")
            raise ApiError(503, "sms_unavailable", "The code could not be sent now") from exc
    return Response(status_code=202)


@router.post(
    "/me/mobile/verify",
    status_code=204,
    response_class=Response,
    summary="Verify my mobile number with the code sent to it (FR-009-36)",
)
async def verify_mobile(request: Request, claims: ClaimsDep, body: MobileCode) -> Response:
    refusal: ApiError | None = None
    async with request_context(request, claims) as ctx:
        user = ctx.user
        number = mobile_codes.e164(user["mobile_country_code"], user["phone"])
        sent_to = await mobile_codes.check(
            ctx.cur, user_id=user["id"], purpose="verify", answer=body.code
        )
        if number is None or sent_to != number:
            # Counted (committed below) and then refused; a code for an older number is wrong.
            refusal = ApiError(422, "code_wrong", "The code is wrong or has expired")
        else:
            await ctx.cur.execute(
                "SELECT 1 FROM platform.users WHERE id <> %s AND status = %s"
                " AND mobile_verified_at IS NOT NULL AND mobile_country_code = %s"
                " AND regexp_replace(phone, '[^0-9]', '', 'g') = %s",
                (
                    user["id"],
                    ACTIVE,
                    user["mobile_country_code"],
                    "".join(ch for ch in user["phone"] if ch.isdigit()),
                ),
            )
            if await ctx.cur.fetchone() is not None:
                refusal = ApiError(
                    409, "mobile_in_use", "Another person here signs in with this number"
                )
            else:
                await ctx.cur.execute(
                    "UPDATE platform.users SET mobile_verified_at = now(), updated_at = now()"
                    " WHERE id = %s",
                    (user["id"],),
                )
                await write_activity(
                    ctx.cur,
                    tenant_id=ctx.tenant_id,
                    user_id=user["id"],
                    action="verify_mobile",
                    entity_type="user",
                    entity_id=user["id"],
                    before={"mobile_verified": user["mobile_verified_at"] is not None},
                    after={"mobile_verified": True},
                    request_id=ctx.request_id,
                )
    if refusal is not None:
        raise refusal
    return Response(status_code=204)


def _access_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "unauthorized", "Sign in again")
    return token


@router.post(
    "/me/password",
    status_code=204,
    response_class=Response,
    summary="Change my password (FR-009-37); restarts the expiry clock",
)
async def change_password(request: Request, claims: ClaimsDep, body: PasswordChange) -> Response:
    identity = request.app.state.identity
    if identity is None:
        raise ApiError(503, "identity_unavailable", "Passwords cannot be changed now")
    async with request_context(request, claims) as ctx:
        try:
            await asyncio.to_thread(
                identity.change_password,
                access_token=_access_token(request),
                previous=body.current_password,
                proposed=body.new_password,
            )
        except IdentityError as exc:
            if exc.code == "identity_refused":
                raise ApiError(422, "password_wrong", "The current password is wrong") from exc
            if exc.code == "identity_weak_password":
                raise ApiError(
                    422, "password_weak", "The new password does not meet the password rule"
                ) from exc
            if exc.code == "identity_busy":
                raise ApiError(
                    429, "too_many_tries", "Too many tries. Wait and try again."
                ) from exc
            raise ApiError(503, "identity_unavailable", "Passwords cannot be changed now") from exc
        await ctx.cur.execute(
            "UPDATE platform.users SET password_changed_at = now(), updated_at = now()"
            " WHERE id = %s",
            (ctx.user["id"],),
        )
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            action="change_password",
            entity_type="user",
            entity_id=ctx.user["id"],
            before=None,
            after=None,
            request_id=ctx.request_id,
        )
    return Response(status_code=204)
