"""Invitations by GetAudits' own staff: companies and colleagues (feature 033 T2; FR-033-10, 11,
14, 18). The platform says on each request whether the caller is staff, with a second step."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from getaudits_joining import invite
from getaudits_joining.access import Caller, CallerDep, path_id
from getaudits_joining.routes.invitations import Params, Search, listed
from getaudits_joining.schemas import (
    ColleagueIn,
    CompanyIn,
    InvitationOut,
    InvitationPage,
    Kind,
    LinkOut,
    SentOut,
    State,
)

router = APIRouter(prefix="/staff/invitations")


async def staff(caller: CallerDep) -> Caller:
    await caller.ask("staff_invite")
    return caller


StaffDep = Annotated[Caller, Depends(staff)]


@router.get(
    "",
    response_model=InvitationPage,
    response_model_by_alias=True,
    summary="Invitations to companies and colleagues, newest first",
)
async def list_invitations(
    caller: StaffDep,
    params: Params,
    state: State | None = None,
    kind: Kind | None = None,
    q: Search = None,
) -> InvitationPage:
    return await listed(caller, invite.STAFF, params, state, kind, q)


@router.post(
    "/companies",
    response_model=SentOut,
    response_model_by_alias=True,
    status_code=201,
    summary="Invite a company; it is made when its Owner accepts",
)
async def invite_company(body: CompanyIn, caller: CallerDep) -> SentOut:
    row, sent = await invite.by_staff(
        caller,
        "company",
        body.email,
        {"company_name": body.company_name, "trial_days": body.trial_days},
        body.message,
        body.first_name,
        body.last_name,
    )
    return SentOut(invitation=InvitationOut.of(row, caller.now), sent=sent)


@router.post(
    "/colleagues",
    response_model=SentOut,
    response_model_by_alias=True,
    status_code=201,
    summary="Invite a colleague in a staff role (product owner only)",
)
async def invite_colleague(body: ColleagueIn, caller: CallerDep) -> SentOut:
    row, sent = await invite.by_staff(
        caller,
        "staff",
        body.email,
        {"role": body.role},
        body.message,
        body.first_name,
        body.last_name,
    )
    return SentOut(invitation=InvitationOut.of(row, caller.now), sent=sent)


@router.post(
    "/{invitation_id}/confirm",
    response_model=SentOut,
    response_model_by_alias=True,
    summary="Another product owner agrees to a new one, and the invitation is sent",
)
async def confirm(invitation_id: str, caller: StaffDep) -> SentOut:
    row, sent = await invite.confirm(caller, path_id(invitation_id))
    return SentOut(invitation=InvitationOut.of(row, caller.now), sent=sent)


@router.post(
    "/{invitation_id}/send-again",
    response_model=SentOut,
    response_model_by_alias=True,
    summary="Email a new link; the old one stops working",
)
async def send_again(invitation_id: str, caller: StaffDep) -> SentOut:
    row, _, sent = await invite.renew(caller, path_id(invitation_id), invite.STAFF, send=True)
    return SentOut(invitation=InvitationOut.of(row, caller.now), sent=sent)


@router.post(
    "/{invitation_id}/link",
    response_model=LinkOut,
    response_model_by_alias=True,
    summary="A new link to hand over; the old one stops working",
)
async def copy_link(invitation_id: str, caller: StaffDep) -> LinkOut:
    row, link, _ = await invite.renew(caller, path_id(invitation_id), invite.STAFF, send=False)
    return LinkOut(link=link, ends_at=row["ends_at"])


@router.post(
    "/{invitation_id}/withdraw",
    response_model=InvitationOut,
    response_model_by_alias=True,
    summary="Stop an invitation; its link stops working",
)
async def withdraw(invitation_id: str, caller: StaffDep) -> InvitationOut:
    row = await invite.withdraw(caller, path_id(invitation_id), invite.STAFF)
    return InvitationOut.of(row, caller.now)
