"""The approval workflows that apply to a checklist (028 T4; FR-028-05, 06).

Read only. The answer names what the caller may see and says how many more there are; it never
names those. Another tenant's rows cannot be read here: every query runs in the tenant transaction.
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from getaudits_workflows.access import VIEW, Context, path_id
from getaudits_workflows.routes.workflows import ACTIVE, _scope_of

router = APIRouter(tags=["checklist uses"])
MOST = 100  # names in one answer; `total` still counts them all


class ChecklistUse(BaseModel):
    id: str
    name: str
    note: str


class ChecklistUses(BaseModel):
    items: list[ChecklistUse]
    total: int = Field(description="How many the caller may see")
    hidden: int = Field(description="How many more there are outside the caller's access")


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


@router.get(
    "/checklist-uses/{checklist_id}",
    response_model=ChecklistUses,
    summary="Active workflows that apply to a checklist, by name or because they apply to all",
)
async def checklist_uses(ctx: Context, checklist_id: str) -> ChecklistUses:
    checklist_id = path_id(checklist_id, "Checklist")
    await ctx.cur.execute(
        "SELECT * FROM workflows.workflows WHERE status = %s"
        " AND (checklist_ids = '{}' OR checklist_ids @> %s::text[]) ORDER BY lower(name), id",
        (ACTIVE, [checklist_id]),
    )
    rows = await ctx.cur.fetchall()
    # Reach depends on each capsule, so it is applied here; a tenant has few workflows.
    seen = [r for r in rows if ctx.can_reach(VIEW, _scope_of(r))]
    items = [
        ChecklistUse(
            id=r["id"],
            name=r["name"],
            note=f"{'Audits' if r['kind'] == 'audit' else 'Actions'},"
            f" {_count(len(r['levels']), 'level', 'levels')}",
        )
        for r in seen[:MOST]
    ]
    return ChecklistUses(items=items, total=len(seen), hidden=len(rows) - len(seen))
