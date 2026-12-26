"""The two routes behind the link in an invitation (feature 033 T2). No sign-in is needed."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from getaudits_shared.passwords import RULES

from getaudits_joining import join
from getaudits_joining.access import request_id_of
from getaudits_joining.schemas import JoinedOut, JoinIn, LookIn, LookOut, Rule

router = APIRouter(prefix="/join")


async def visitor(request: Request) -> join.Visitor:
    state = request.app.state
    someone = join.Visitor(
        state.pool, state.platform, state.tools, request_id_of(request), state.clock()
    )
    await join.count_try(request, someone)
    return someone


VisitorDep = Annotated[join.Visitor, Depends(visitor)]


@router.post(
    "/look",
    response_model=LookOut,
    response_model_by_alias=True,
    summary="What an invitation offers, or why it is over",
)
async def look(body: LookIn, someone: VisitorDep) -> LookOut:
    row = await join.look(someone, body.link)
    details = row["details"]
    over = LookOut(
        state=row["shown"],
        kind=row["kind"],
        company_name=details.get("company_name") or row["company_name"],
        invited_by_name=row["invited_by_name"],
    )
    if row["shown"] != "waiting":
        return over
    return over.model_copy(
        update={
            "email": row["email"],
            "first_name": row["first_name"],
            "last_name": row["last_name"],
            "role": details.get("role") or details.get("role_name"),
            "licence_type": details.get("licence_type"),
            "location_names": details.get("location_names") or [],
            "trial_days": details.get("trial_days"),
            "message": row["message"],
            "ends_at": row["ends_at"],
            "password_rules": [Rule(code=c, text=t) for c, t in RULES],
        }
    )


@router.post(
    "/accept",
    response_model=JoinedOut,
    response_model_by_alias=True,
    summary="Join with the password they chose; the page then signs them in",
)
async def accept(body: JoinIn, someone: VisitorDep) -> JoinedOut:
    made = await join.accept(
        someone, body.link, body.first_name, body.last_name, body.password.get_secret_value()
    )
    return JoinedOut(**made)
