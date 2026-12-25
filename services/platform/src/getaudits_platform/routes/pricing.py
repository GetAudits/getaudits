"""`GET /pricing` (feature 022 T1; FR-022-03; AC-022-01): the plans and prices, for anyone.

No token: the sign-up page shows them before there is an account. It holds no Razorpay ids and
nothing about any tenant.
"""

from fastapi import APIRouter, Request, Response

from getaudits_platform.billing import CURRENCY
from getaudits_platform.routes.billing import plan_out
from getaudits_platform.schemas.billing import PricingOut

router = APIRouter(tags=["billing"])


@router.get(
    "/pricing",
    response_model=PricingOut,
    response_model_by_alias=True,
    summary="Plans and prices before tax (022); no token needed",
)
def pricing(request: Request, response: Response) -> PricingOut:
    response.headers["Cache-Control"] = "public, max-age=300"
    return PricingOut(
        currency=CURRENCY, plans=[plan_out(p) for p in request.app.state.billing.catalogue.plans]
    )
