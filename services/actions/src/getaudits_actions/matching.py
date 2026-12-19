"""Which configuration and which assignee rule apply (006 plan A9; FR-006-04, FR-006-24).

Configuration: the active one scoped to the checklist, else one scoped to an intersecting
department, else the default. Assignee rule: the active `checklist_location` rule matching both,
then `checklist`, then `location`, then the default. An ad hoc action has no checklist: an
`ad_hoc` rule for its location (or for every location) comes first, then `location`, then the
default. Ties go to the most recently updated, then the lowest id, so the answer is stable.
"""

from typing import Any

from psycopg import AsyncCursor

CONFIGURATION_RANK = """
CASE
  WHEN %(checklist)s::text IS NOT NULL AND %(checklist)s::text = ANY(scope_checklist_ids) THEN 1
  WHEN scope_department_ids && %(departments)s::text[] THEN 2
  WHEN is_default THEN 3
END
"""

RULE_RANK = """
CASE
  WHEN %(checklist)s::text IS NULL THEN
    CASE
      WHEN rule_type = 'ad_hoc'
        AND (location_ids = '{}' OR %(location)s::text = ANY(location_ids)) THEN 1
      WHEN rule_type = 'location' AND %(location)s::text = ANY(location_ids) THEN 3
      WHEN is_default THEN 4
    END
  WHEN rule_type = 'checklist_location' AND %(checklist)s::text = ANY(checklist_ids)
    AND %(location)s::text = ANY(location_ids) THEN 1
  WHEN rule_type = 'checklist' AND %(checklist)s::text = ANY(checklist_ids) THEN 2
  WHEN rule_type = 'location' AND %(location)s::text = ANY(location_ids) THEN 3
  WHEN is_default THEN 4
END
"""


async def applying_configuration(
    cur: AsyncCursor, checklist_id: str | None, department_ids: list[str]
) -> dict[str, Any] | None:
    """The configuration row that applies, or None when the tenant has none yet."""
    await cur.execute(
        f"SELECT *, {CONFIGURATION_RANK} AS rank FROM actions.configurations"  # noqa: S608 (constant SQL; values are bound)
        f" WHERE status = 1 AND {CONFIGURATION_RANK} IS NOT NULL"
        " ORDER BY rank, updated_at DESC, id LIMIT 1",
        {"checklist": checklist_id, "departments": department_ids},
    )
    return await cur.fetchone()


async def matching_rule(
    cur: AsyncCursor, checklist_id: str | None, location_id: str
) -> dict[str, Any] | None:
    """The assignee rule that applies, or None when no rule matches and there is no default."""
    await cur.execute(
        f"SELECT *, {RULE_RANK} AS rank FROM actions.assignee_rules"  # noqa: S608 (constant SQL; values are bound)
        f" WHERE status = 1 AND {RULE_RANK} IS NOT NULL"
        " ORDER BY rank, updated_at DESC, id LIMIT 1",
        {"checklist": checklist_id, "location": location_id},
    )
    return await cur.fetchone()
