"""Forgot password (feature 034; FR-034-02 to 10). No token is needed for these routes.

- `POST /sign-in/reset` sends a link to the address, if it has an account. The answer, and the
  least time it takes, are the same when it has none.
- `POST /sign-in/reset/look` says which address a link is for, with the password rules.
- `POST /sign-in/reset/set` sets the password. The page then signs in as usual, so the second step
  and the organisation's rules still apply.
"""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Request, Response
from getaudits_shared import passwords
from getaudits_shared.errors import ApiError
from getaudits_shared.mail import Email
from pydantic import Field

from getaudits_platform import password_reset, sign_in_limits
from getaudits_platform.context import request_id_of
from getaudits_platform.identity import IdentityError
from getaudits_platform.password_reset import LinkOverError, ResetLinks
from getaudits_platform.routes.sign_in import refused
from getaudits_platform.schemas.base import ApiModel

log = logging.getLogger(__name__)
router = APIRouter(tags=["sign-in"])


class ResetRequest(ApiModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")


class ResetLink(ApiModel):
    link: str = Field(
        min_length=1, max_length=200, description="The part of the address after the #."
    )


class ResetPassword(ResetLink):
    new_password: str = Field(min_length=1, max_length=256)


class PasswordRule(ApiModel):
    code: str
    text: str


class ResetLinkOut(ApiModel):
    email: str
    password_rules: list[PasswordRule]


class PasswordWasReset(ApiModel):
    email: str


def _parts(request: Request) -> tuple[Any, ResetLinks]:
    """The sign-in service and the links; 503 for everyone when something is not set up."""
    state = request.app.state
    key = state.sign_up.hash_key
    if None in (state.pool, state.identity, state.mail) or not key or not state.public_origin:
        raise ApiError(503, "reset_unavailable", "Passwords cannot be reset now")
    return state.identity, ResetLinks(key=key, origin=state.public_origin)


async def _send(request: Request, email: Email) -> None:
    try:
        await asyncio.to_thread(request.app.state.mail.send, email)
    except Exception as exc:
        # The error's own text may hold the address, so only its kind is logged.
        log.error("a %s email was not sent: %s", email.tags["kind"], type(exc).__name__)


async def _send_link(request: Request, identity: Any, links: ResetLinks, email: str) -> None:
    """Never fails the request: a failure would say that the address has an account."""
    try:
        link = await password_reset.make_link(request.app.state.pool, identity, links, email)
    except Exception as exc:
        log.error("a password link was not made: %s", type(exc).__name__)
        return
    if link:
        await _send(request, password_reset.link_email(email, link))


async def _over(request: Request) -> ApiError:
    await sign_in_limits.failed(request, "reset")
    return ApiError(
        404, "reset_link_over", "This link does not work, or no longer does. Ask for a new one."
    )


@router.post(
    "/sign-in/reset",
    status_code=202,
    response_class=Response,
    summary="Ask for a link to choose a new password (FR-034-02); no token needed",
)
async def ask_for_reset(request: Request, body: ResetRequest) -> Response:
    # Every request counts, whether or not the address is known: the answer must not tell.
    await sign_in_limits.check(request, "reset")
    await sign_in_limits.failed(request, "reset")
    identity, links = _parts(request)
    # Sending takes longer than not sending, so every answer takes at least this long.
    await asyncio.gather(
        _send_link(request, identity, links, body.email.strip().lower()),
        asyncio.sleep(request.app.state.reset_seconds),
    )
    return Response(status_code=202)


@router.post(
    "/sign-in/reset/look",
    response_model=ResetLinkOut,
    response_model_by_alias=True,
    summary="Which address a password link is for (FR-034-04); no token needed",
)
async def look_at_reset(request: Request, body: ResetLink) -> ResetLinkOut:
    await sign_in_limits.check(request, "reset")
    _, links = _parts(request)
    try:
        email = await password_reset.look(request.app.state.pool, links, body.link)
    except LinkOverError:
        raise await _over(request) from None
    return ResetLinkOut(
        email=email,
        password_rules=[PasswordRule(code=code, text=text) for code, text in passwords.RULES],
    )


@router.post(
    "/sign-in/reset/set",
    response_model=PasswordWasReset,
    response_model_by_alias=True,
    summary="Choose a new password with a link (FR-034-05, 06); no token needed",
)
async def set_reset_password(request: Request, body: ResetPassword) -> PasswordWasReset:
    await sign_in_limits.check(request, "reset")
    identity, links = _parts(request)
    broken = passwords.broken_text(body.new_password)
    if broken:
        raise ApiError(422, "password_weak", broken)
    try:
        email = await password_reset.set_password(
            request.app.state.pool,
            identity,
            links,
            body.link,
            body.new_password,
            request_id_of(request),
        )
    except LinkOverError:
        raise await _over(request) from None
    except IdentityError as exc:
        if exc.code in ("identity_weak_password", "identity_busy"):
            raise refused(exc) from exc
        raise ApiError(503, "reset_unavailable", "Passwords cannot be reset now") from exc
    await _send(request, password_reset.changed_email(email, links.origin))
    return PasswordWasReset(email=email)
