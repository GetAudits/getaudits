"""`GET /api/platform/permission-catalogue` (feature 002; FR-002-23, FR-002-24)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from getaudits_shared.auth import Claims, current_claims

from getaudits_platform.context import request_context
from getaudits_platform.features import CATALOGUE, LEVELS, actions_for, extra_action
from getaudits_platform.schemas.catalogue import CatalogueExtraOut, CatalogueOut, CatalogueRowOut

router = APIRouter()


@router.get(
    "/permission-catalogue",
    response_model=CatalogueOut,
    summary="Feature access rows, levels and licence ceilings",
)
async def get_catalogue(
    request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> CatalogueOut:
    async with request_context(request, claims):
        pass  # any active signed-in user may read the catalogue
    return CatalogueOut(
        levels=list(LEVELS),
        rows=[
            CatalogueRowOut(
                feature=row.feature,
                label=row.label,
                group=row.group,
                ceiling=dict(row.ceiling),
                coming_soon=row.coming_soon,
                actions_by_level={lvl: sorted(actions_for(row, lvl)) for lvl in LEVELS},
                extras=[
                    CatalogueExtraOut(name=name, action=extra_action(row, name), tiers=list(tiers))
                    for name, tiers in row.extras.items()
                ],
            )
            for row in CATALOGUE
        ],
    )
