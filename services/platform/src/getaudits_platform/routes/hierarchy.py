"""Hierarchy nodes, read only: feeds the location form (FR-001-10)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from getaudits_shared.auth import Claims, current_claims

from getaudits_platform.access import require_action
from getaudits_platform.context import request_context
from getaudits_platform.repo.locations import hierarchy_nodes
from getaudits_platform.schemas.locations import HierarchyNodeOut

router = APIRouter(tags=["hierarchy"])


@router.get(
    "/hierarchy-nodes",
    response_model=list[HierarchyNodeOut],
    summary="Active hierarchy nodes, optionally of one hierarchy type",
)
async def list_hierarchy_nodes(
    request: Request,
    claims: Annotated[Claims, Depends(current_claims)],
    hierarchy_type: str | None = None,
) -> list[HierarchyNodeOut]:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, "feat:locations", "location:portal:view")
        rows = await hierarchy_nodes(ctx.cur, hierarchy_type)
    return [HierarchyNodeOut.model_validate(r) for r in rows]
