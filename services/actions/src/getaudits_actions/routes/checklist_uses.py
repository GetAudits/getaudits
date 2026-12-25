"""The rules that say who gets the actions of a checklist (028 T4; FR-028-05, 06).

Read only. The answer names what the caller may see and says how many more there are; it never
names those. Another tenant's rows cannot be read here: every query runs in the tenant transaction.
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from getaudits_actions.access import SETTINGS_VIEW, Context, path_id
from getaudits_actions.routes.common import ACTIVE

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
    summary="Active assignee rules for a checklist, and the default rule",
)
async def checklist_uses(ctx: Context, checklist_id: str) -> ChecklistUses:
    checklist_id = path_id(checklist_id, "Checklist")
    await ctx.cur.execute(
        "SELECT id, name, is_default, jsonb_array_length(assignees) AS people"
        " FROM actions.assignee_rules"
        " WHERE status = %s AND (is_default OR checklist_ids @> %s::text[])"
        " ORDER BY is_default, lower(name), id",
        (ACTIVE, [checklist_id]),
    )
    rows = await ctx.cur.fetchall()
    seen = rows if ctx.has(SETTINGS_VIEW) else []
    items = [
        ChecklistUse(
            id=r["id"],
            name=r["name"],
            note="When no other rule fits"
            if r["is_default"]
            else f"Actions go to {_count(r['people'], 'person', 'people')}",
        )
        for r in seen[:MOST]
    ]
    return ChecklistUses(items=items, total=len(seen), hidden=len(rows) - len(seen))
