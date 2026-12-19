"""Permission set payloads (feature 002 T7; FR-002-23, 25, 26; plan A5).

The stored payload keeps the 001 capsule shape (entityIds, locationIds, departmentIds,
checklistIds, flags, policies with actionScopes) and adds `levels`, `locationTags`,
`hierarchyNodeIds` and `checklistTagIds`. `departmentIds` is the checklist selection by
department; with `checklistIds` and `checklistTagIds` it is applied by the forms service
(plan A18). Tag and hierarchy selections are dynamic: they are resolved to location ids
each time access is loaded, so locations that later match are included (AC-002-13).
"""

from collections.abc import Iterable, Mapping
from typing import Any

from psycopg import AsyncCursor

from getaudits_platform.features import (
    CATALOGUE,
    LEVELS,
    actions_for,
    extra_action,
    extra_actions,
)

# Stands for "a dynamic selection that matches no location today". An empty location list
# means "no restriction", so an empty match must not be stored as empty.
NO_MATCH = "0" * 32


def grants_for(
    levels: Mapping[str, str], extras: Mapping[str, Iterable[str]] | None = None
) -> dict[str, tuple[str, ...]]:
    """Actions per feature for the levels, plus each row's extra capabilities (004 plan A5).

    An extra name the row does not offer still becomes an action, so the tier check reports it
    as unknown rather than dropping it silently.
    """
    by_feature = {row.feature: row for row in CATALOGUE}
    out: dict[str, set[str]] = {}
    for feature, level in levels.items():
        row = by_feature.get(feature)
        actions = set(actions_for(row, level)) if row is not None else set()
        if row is None and level != "off":
            actions = {f"{feature}:unknown"}
        if actions:
            out.setdefault(feature, set()).update(actions)
    for feature, names in (extras or {}).items():
        row = by_feature.get(feature)
        entity = row.entity if row is not None else feature
        for name in names:
            out.setdefault(feature, set()).add(
                extra_action(row, name) if row is not None else f"{entity}:{name}"
            )
    return {feature: tuple(sorted(actions)) for feature, actions in out.items()}


def extras_from_grants(grants: Mapping[str, Iterable[str]]) -> dict[str, list[str]]:
    """Extra capability names per row, for rows that hold any."""
    out: dict[str, list[str]] = {}
    for row in CATALOGUE:
        offered = extra_actions(row)
        held = sorted(offered[a] for a in grants.get(row.feature, ()) if a in offered)
        if held:
            out[row.feature] = held
    return out


def levels_from_grants(grants: Mapping[str, Iterable[str]]) -> dict[str, str]:
    """The highest level per catalogue row whose actions are all granted."""
    out: dict[str, str] = {}
    for row in CATALOGUE:
        held = frozenset(grants.get(row.feature, ()))
        level = "off"
        for candidate in LEVELS:
            if actions_for(row, candidate) <= held:
                level = candidate
        out[row.feature] = level
    return out


def build_payload(
    levels: Mapping[str, str],
    *,
    company_ids: Iterable[str],
    location_ids: Iterable[str],
    location_tags: Iterable[str],
    hierarchy_node_ids: Iterable[str],
    department_ids: Iterable[str],
    checklist_ids: Iterable[str] = (),
    checklist_tag_ids: Iterable[str] = (),
    extras: Mapping[str, Iterable[str]] | None = None,
) -> dict[str, Any]:
    grants = grants_for(levels, extras)
    return {
        "entityIds": sorted(set(company_ids)),
        "locationIds": sorted(set(location_ids)),
        "locationTags": sorted(set(location_tags)),
        "hierarchyNodeIds": sorted(set(hierarchy_node_ids)),
        "departmentIds": sorted(set(department_ids)),
        "checklistIds": sorted(set(checklist_ids)),
        "checklistTagIds": sorted(set(checklist_tag_ids)),
        "flags": {},
        "levels": {feature: level for feature, level in levels.items() if level != "off"},
        "policies": {
            feature: {"actionScopes": {action: {} for action in actions}}
            for feature, actions in grants.items()
        },
    }


async def dynamic_locations(
    cur: AsyncCursor, tags: Iterable[str], node_ids: Iterable[str]
) -> list[str]:
    """Active locations carrying any of the tags or under any of the hierarchy nodes."""
    tags, node_ids = sorted(set(tags)), sorted(set(node_ids))
    if not tags and not node_ids:
        return []
    await cur.execute(
        "WITH RECURSIVE below(id) AS ("
        " SELECT id FROM platform.hierarchy_nodes WHERE id = ANY(%s::text[])"
        " UNION SELECT n.id FROM platform.hierarchy_nodes n JOIN below b ON n.parent_id = b.id)"
        " SELECT l.id FROM platform.locations l WHERE l.status = 1"
        " AND (l.tags && %s::text[] OR l.hierarchy_node_id IN (SELECT id FROM below))"
        " ORDER BY l.id",
        (node_ids, tags),
    )
    return [row["id"] for row in await cur.fetchall()]


async def with_dynamic(cur: AsyncCursor, row: Mapping[str, Any]) -> dict[str, Any]:
    """A policy row whose payload has its dynamic selections resolved into locationIds."""
    payload = row.get("policy_payload") or {}
    tags = payload.get("locationTags") or []
    nodes = payload.get("hierarchyNodeIds") or []
    if not tags and not nodes:
        return dict(row)
    found = await dynamic_locations(cur, tags, nodes)
    locations = sorted(set(payload.get("locationIds") or []) | set(found)) or [NO_MATCH]
    return {**row, "policy_payload": {**payload, "locationIds": locations}}
