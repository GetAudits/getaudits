"""Setting up, turning off and resetting a second step (feature 031 T3; FR-031-07, 12 to 14).

- `POST /me/second-step/begin` gives a key for an authenticator app.
- `POST /me/second-step/confirm` turns it on after a right code, and ends the person's other
  sessions, which began without one.
- `POST /me/second-step/off` turns it off. It takes the password and a code, which the sign-in
  service checks as a full sign-in; refused where the organisation's rule covers the person.
- `POST /users/{id}/second-step/reset` is for a lost phone: it removes the step, ends every session
  of that person and emails them. Only an Owner resets an Owner, and nobody resets their own.

Codes, keys and passwords are never logged. Wrong codes count towards the address limits of 026.
"""

import asyncio
import logging
from typing import Annotated, Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError

from getaudits_platform import second_step, sign_in_limits
from getaudits_platform.access import require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.governance import read_governance
from getaudits_platform.identity import IdentityError, SecondStepChallenge
from getaudits_platform.repo import users as repo
from getaudits_platform.routes.help import send_later
from getaudits_platform.routes.my_sign_in import access_token
from getaudits_platform.routes.sessions import end_all_of
from getaudits_platform.schemas.second_step import SecondStepCode, SecondStepKey, SecondStepOff

log = logging.getLogger(__name__)
router = APIRouter(tags=["second-step"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]


def _unavailable() -> ApiError:
    return ApiError(503, "second_step_unavailable", "A second step cannot be set up now")


def _wrong() -> ApiError:
    return ApiError(422, "code_wrong", "The code is wrong. Wait for the next one and try again.")


async def _call(request: Request, method: str, **params: Any) -> Any:
    identity = request.app.state.identity
    if identity is None:
        raise _unavailable()
    return await asyncio.to_thread(getattr(identity, method), **params)


def _refused(exc: IdentityError) -> ApiError:
    if exc.code == "identity_busy":
        return ApiError(429, "too_many_tries", "Too many tries. Wait and try again.")
    return _unavailable()


async def _record(ctx: RequestContext, user_id: str, action: str, *, on: bool) -> None:
    await ctx.cur.execute(
        "UPDATE platform.users SET second_step_at = CASE WHEN %s THEN now() END,"
        " updated_at = now() WHERE id = %s",
        (on, user_id),
    )
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="user",
        entity_id=user_id,
        before={"second_step": not on},
        after={"second_step": on},
        request_id=ctx.request_id,
    )


async def _can_set_up(ctx: RequestContext) -> None:
    """Asked at both steps, since the settings may change between them."""
    if ctx.user["second_step_at"] is not None:
        raise ApiError(409, "second_step_on", "Your second step is already on")
    if not (await read_governance(ctx.cur))["password_sign_in"]:
        raise ApiError(
            409, "password_sign_in_off", "A second step goes with email and password sign-in"
        )


@router.post(
    "/me/second-step/begin",
    response_model=SecondStepKey,
    summary="Get a key for my authenticator app (FR-031-07)",
)
async def begin(request: Request, response: Response, claims: ClaimsDep) -> SecondStepKey:
    async with request_context(request, claims, before_second_step=True) as ctx:
        await _can_set_up(ctx)
        email = ctx.user["email"]
    try:
        key = await _call(
            request, "begin_second_step", email=email, access_token=access_token(request)
        )
    except IdentityError as exc:
        raise _refused(exc) from exc
    response.headers["Cache-Control"] = "no-store"
    label = quote(f"GetAudits:{email}", safe=":@")
    return SecondStepKey(
        key=key,
        uri=f"otpauth://totp/{label}?{urlencode({'secret': key, 'issuer': 'GetAudits'})}",
    )


@router.post(
    "/me/second-step/confirm",
    status_code=204,
    response_class=Response,
    summary="Turn my second step on with its first code (FR-031-07)",
)
async def confirm(request: Request, claims: ClaimsDep, body: SecondStepCode) -> Response:
    await sign_in_limits.check(request, "password")
    try:
        async with request_context(request, claims, before_second_step=True) as ctx:
            await _can_set_up(ctx)
            await _call(
                request,
                "confirm_second_step",
                email=ctx.user["email"],
                access_token=access_token(request),
                code=body.code,
            )
            await _record(ctx, ctx.user["id"], "turn_on_second_step", on=True)
            await end_all_of(ctx, ctx.user["id"], but=ctx.session_id)
    except IdentityError as exc:
        if exc.code == "identity_code_wrong":
            await sign_in_limits.failed(request, "password")
            raise _wrong() from exc
        raise _refused(exc) from exc
    return Response(status_code=204)


@router.post(
    "/me/second-step/off",
    status_code=204,
    response_class=Response,
    summary="Turn my second step off with my password and a code (FR-031-12)",
)
async def turn_off(request: Request, claims: ClaimsDep, body: SecondStepOff) -> Response:
    await sign_in_limits.check(request, "password")
    client_id = getattr(request.app.state.settings, "cognito_client_id", "")
    try:
        async with request_context(request, claims) as ctx:
            user = ctx.user
            if user["second_step_at"] is None:
                raise ApiError(409, "second_step_off", "Your second step is already off")
            if second_step.covers(user["second_step_rule"], user):
                raise ApiError(
                    409, "second_step_required", "Your organisation asks you to keep a second step"
                )
            asked = await _call(
                request,
                "sign_in_with_password",
                email=user["email"],
                password=body.password,
                client_id=client_id,
            )
            if isinstance(asked, SecondStepChallenge):
                tokens = await _call(
                    request,
                    "answer_second_step",
                    email=user["email"],
                    session=asked.session,
                    code=body.code,
                    client_id=client_id,
                )
                # Only the proof was wanted, not another session.
                await _call(
                    request, "end_session", refresh_token=tokens.refresh_token, client_id=client_id
                )
            else:
                raise _unavailable()
            await _call(request, "remove_second_step", email=user["email"])
            await _record(ctx, user["id"], "turn_off_second_step", on=False)
    except IdentityError as exc:
        if exc.code == "identity_refused":
            await sign_in_limits.failed(request, "password")
            raise ApiError(422, "password_wrong", "The password is wrong") from exc
        if exc.code == "identity_code_wrong":
            await sign_in_limits.failed(request, "password")
            raise _wrong() from exc
        raise _refused(exc) from exc
    return Response(status_code=204)


def _reset_text(name: str, by: str, origin: str) -> str:
    return "\n\n".join(
        [
            f"Hello {name},",
            f"{by} reset the second step of your GetAudits sign-in and signed you out everywhere.",
            "Sign in with your email and password, then set the second step up again in My"
            f" account:\n{origin.rstrip('/')}/account",
            "If you did not ask for this, tell your administrator and change your password.",
            "GetAudits",
        ]
    )


@router.post(
    "/users/{user_id}/second-step/reset",
    status_code=204,
    response_class=Response,
    summary="Reset the second step of someone who lost their phone (FR-031-13)",
)
async def reset(
    request: Request, background: BackgroundTasks, claims: ClaimsDep, user_id: str
) -> Response:
    try:
        async with request_context(request, claims) as ctx:
            if not ctx.user["is_owner"]:
                require_action(ctx.access, "feat:users", "user:portal:edit")
            person = await repo.get(ctx.cur, user_id, for_update=True)
            if person is None:
                raise ApiError(404, "not_found", "User not found")
            if person["id"] == ctx.user["id"]:
                raise ApiError(409, "own_second_step", "Someone else must reset your second step")
            if person["is_owner"] and not ctx.user["is_owner"]:
                raise ApiError(403, "owner_only", "Only an Owner can reset an Owner's second step")
            if not person["second_step_on"]:
                raise ApiError(409, "second_step_off", "This person has no second step")
            await _call(request, "remove_second_step", email=person["email"])
            await _record(ctx, person["id"], "reset_second_step", on=False)
            await end_all_of(ctx, person["id"])
            by = ctx.user["name"]
    except IdentityError as exc:
        raise _refused(exc) from exc
    send_later(
        background,
        request,
        person["email"],
        subject="Your GetAudits second step was reset",
        text=_reset_text(person["name"], by, request.app.state.public_origin),
    )
    return Response(status_code=204)
