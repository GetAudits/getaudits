"""A company's own invitations and their settings (feature 033 T2; FR-033-05 to 09)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from getaudits_shared.pagination import Page, PageParams

from getaudits_joining import invite, repo
from getaudits_joining.access import EDIT, INVITE, Caller, CallerDep, path_id
from getaudits_joining.schemas import (
    InvitationOut,
    InvitationPage,
    Kind,
    LinkOut,
    PeopleIn,
    PeopleOut,
    PersonResult,
    SentOut,
    SettingsIO,
    State,
)

router = APIRouter()


async def listed(
    caller: Caller,
    kinds: tuple[str, ...],
    params: PageParams,
    state: State | None,
    kind: Kind | None,
    q: str | None,
) -> InvitationPage:
    async with caller.tx() as cur:
        rows, total, counts = await repo.page(
            cur,
            kinds,
            caller.now,
            state=state,
            kind=kind if kind in kinds else None,
            search=q,
            limit=params.size,
            offset=params.offset,
        )
    built = Page[InvitationOut].build(
        [InvitationOut.of(r, caller.now) for r in rows], total, params
    )
    return InvitationPage(**dict(built), counts=counts)


Params = Annotated[PageParams, Depends()]
Search = Annotated[str | None, Query(max_length=100)]


async def _people(caller: Caller, body: PeopleIn, *, send: bool) -> PeopleOut:
    caller.require(INVITE)
    asked = [p.model_dump() for p in body.people]
    found = await invite.people(caller, asked, body.message, send=send)
    return PeopleOut(
        people=[
            PersonResult(
                email=f["email"],
                code=f["code"],
                reason=f["message"],
                id=f.get("id"),
                sent=f.get("sent"),
            )
            for f in found
        ]
    )


@router.post(
    "/invitations/check",
    response_model=PeopleOut,
    response_model_by_alias=True,
    summary="Say who can be invited, and why not; nothing is sent",
)
async def check(body: PeopleIn, caller: CallerDep) -> PeopleOut:
    return await _people(caller, body, send=False)


@router.post(
    "/invitations",
    response_model=PeopleOut,
    response_model_by_alias=True,
    summary="Invite people; those who cannot be invited are named with a reason",
)
async def send(body: PeopleIn, caller: CallerDep) -> PeopleOut:
    return await _people(caller, body, send=True)


@router.get(
    "/invitations",
    response_model=InvitationPage,
    response_model_by_alias=True,
    summary="Invitations, newest first, with how many there are in each state",
)
async def list_invitations(
    caller: CallerDep, params: Params, state: State | None = None, q: Search = None
) -> InvitationPage:
    caller.require(INVITE)
    return await listed(caller, invite.PERSON, params, state, None, q)


@router.post(
    "/invitations/{invitation_id}/send-again",
    response_model=SentOut,
    response_model_by_alias=True,
    summary="Email a new link; the old one stops working",
)
async def send_again(invitation_id: str, caller: CallerDep) -> SentOut:
    caller.require(INVITE)
    row, _, sent = await invite.renew(caller, path_id(invitation_id), invite.PERSON, send=True)
    return SentOut(invitation=InvitationOut.of(row, caller.now), sent=sent)


@router.post(
    "/invitations/{invitation_id}/link",
    response_model=LinkOut,
    response_model_by_alias=True,
    summary="A new link to hand over; the old one stops working",
)
async def copy_link(invitation_id: str, caller: CallerDep) -> LinkOut:
    caller.require(INVITE)
    row, link, _ = await invite.renew(caller, path_id(invitation_id), invite.PERSON, send=False)
    return LinkOut(link=link, ends_at=row["ends_at"])


@router.post(
    "/invitations/{invitation_id}/withdraw",
    response_model=InvitationOut,
    response_model_by_alias=True,
    summary="Stop an invitation; its link stops working",
)
async def withdraw(invitation_id: str, caller: CallerDep) -> InvitationOut:
    caller.require(INVITE)
    row = await invite.withdraw(caller, path_id(invitation_id), invite.PERSON)
    return InvitationOut.of(row, caller.now)


@router.get(
    "/settings",
    response_model=SettingsIO,
    response_model_by_alias=True,
    summary="How long invitations work, reminders, domains and the usual message",
)
async def read_settings(caller: CallerDep) -> SettingsIO:
    caller.require(INVITE)
    async with caller.tx() as cur:
        return SettingsIO(**await repo.settings(cur))


@router.put(
    "/settings",
    response_model=SettingsIO,
    response_model_by_alias=True,
    summary="Change the invitation settings",
)
async def save_settings(body: SettingsIO, caller: CallerDep) -> SettingsIO:
    caller.require(EDIT)
    invite.refuse_web_address(body.message)
    after = body.model_dump() | {"domains": sorted(set(body.domains))}
    async with caller.tx() as cur:
        before = dict(await repo.settings(cur))
        if before != after:
            await repo.save_settings(cur, caller.tenant_id, after, caller.now)
            await caller.log(cur, "update", caller.tenant_id, before, after, "invitation_settings")
    return SettingsIO(**after)
