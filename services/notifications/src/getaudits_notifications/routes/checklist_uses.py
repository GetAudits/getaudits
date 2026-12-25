"""The report emails that follow a checklist (028 T4; FR-028-05, 06).

Read only. The answer names what the caller may see and says how many more there are; it never
names those. Another tenant's rows cannot be read here: every query runs in the tenant transaction.
"""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from getaudits_notifications.access import DISTRIBUTION, RULE_VIEW, Context, path_id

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


def _to(stored: dict[str, Any]) -> str:
    """Who gets it, as a count: the names stay on the rule's own page."""
    n = sum(len(v) for v in stored.values() if isinstance(v, list))
    return f"Email to {_count(n, 'recipient', 'recipients')}" if n else "Email by hierarchy level"


@router.get(
    "/checklist-uses/{checklist_id}",
    response_model=ChecklistUses,
    summary="Active distribution rules that send the reports of a checklist",
)
async def checklist_uses(ctx: Context, checklist_id: str) -> ChecklistUses:
    checklist_id = path_id(checklist_id, "Checklist")
    await ctx.cur.execute(
        "SELECT id, name, recipients FROM notifications.distribution_rules"
        " WHERE active AND NOT archived AND (checklist_ids = '{}' OR checklist_ids @> %s::text[])"
        " ORDER BY lower(name), id",
        ([checklist_id],),
    )
    rows = await ctx.cur.fetchall()
    seen = rows if ctx.capsules(RULE_VIEW, DISTRIBUTION) else []
    items = [
        ChecklistUse(id=r["id"], name=r["name"], note=_to(r["recipients"])) for r in seen[:MOST]
    ]
    return ChecklistUses(items=items, total=len(seen), hidden=len(rows) - len(seen))
