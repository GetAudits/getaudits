"""Sign up for a free trial (feature 021 T1; FR-021-01 to 04, 07; plan Parts).

`POST /sign-up` needs no token. It answers 201 with the new company's code and its sign-in
address, 409 `email_in_use` for an email that already has an account or a trial, and 429
`sign_up_busy` past the limits. A request with the hidden `website` field filled (people never
see it) answers like a sign-up and creates nothing.
"""

import logging

from fastapi import APIRouter, Request
from getaudits_shared.edge import visitor_address
from getaudits_shared.errors import ApiError
from pydantic import Field

from getaudits_platform.identity import IdentityError
from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.sign_up import (
    SignUp,
    SignUpConfig,
    SignUpRefusedError,
    code_base,
    sign_up,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["sign-up"])


class SignUpIn(ApiModel):
    company_name: str = Field(min_length=2, max_length=120)
    first_name: str = Field(min_length=1, max_length=60)
    last_name: str = Field(min_length=1, max_length=60)
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    # Hidden from people; only a program fills it.
    website: str = Field(default="", max_length=200)


class SignUpOut(ApiModel):
    company_code: str
    sign_in_path: str
    trial_days: int


def _config(request: Request) -> SignUpConfig:
    return getattr(request.app.state, "sign_up", None) or SignUpConfig()


@router.post(
    "/sign-up",
    status_code=201,
    response_model=SignUpOut,
    response_model_by_alias=True,
    summary="Sign up for a free trial (021); no token needed",
)
async def sign_up_for_trial(request: Request, body: SignUpIn) -> SignUpOut:
    config = _config(request)
    if not config.enabled:
        raise ApiError(403, "sign_up_off", "Sign-up is not open. Contact GetAudits.")
    name = body.company_name.strip()
    first, last = body.first_name.strip(), body.last_name.strip()
    if len(name) < 2 or not first or not last:
        raise ApiError(422, "invalid", "Enter the company name and your first and last name")
    if body.website:
        log.info("a sign-up with the hidden field filled was ignored")
        code = code_base(name)
        return SignUpOut(
            company_code=code, sign_in_path=f"/login/{code}", trial_days=config.trial_days
        )
    client = request.client.host if request.client else None
    try:
        made = await sign_up(
            request.app.state.pool,
            request.app.state.identity,
            config,
            SignUp(
                company_name=name,
                first_name=first,
                last_name=last,
                email=body.email,
                address=visitor_address(request.headers, client),
            ),
        )
    except SignUpRefusedError as exc:
        if exc.code == "email_in_use":
            raise ApiError(
                409, "email_in_use", "This email already has an account. Sign in instead."
            ) from exc
        raise ApiError(429, "sign_up_busy", "Sign-up is busy. Try again later.") from exc
    except IdentityError as exc:
        log.warning("a sign-up invite failed: %s", exc.code)
        raise ApiError(
            503, "sign_up_unavailable", "Sign-up is not available now. Try again later."
        ) from exc
    code = made["company_code"]
    return SignUpOut(company_code=code, sign_in_path=f"/login/{code}", trial_days=config.trial_days)
