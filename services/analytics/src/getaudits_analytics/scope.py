"""Access scope and filters as SQL over the fact rows (007 T9; FR-007-01, 03, 05; plan A7).

Scope comes from the access grant: each capsule that grants the action limits companies,
locations and checklists (by id, department or checklist tag); capsules combine as a union and an
empty dimension means no restriction (002 plan A6). The filters then narrow inside the scope, so
a filter can never reach a row the scope hides. Location tags are resolved to location ids through
the platform internal function first (plan A6, A7).
"""

from __future__ import annotations

from collections.abc import Sequence

from getaudits_shared.access_grant import GrantCapsule
from psycopg import AsyncCursor, sql

from getaudits_analytics.filters import Filters
from getaudits_analytics.internal import Transport, call

LOCATIONS_PAGE = 5000


def capsule_sql(capsule: GrantCapsule, alias: str) -> sql.Composable:
    """One capsule's scope over an `audit_facts` row: the same rule as the audits service."""
    t = sql.Identifier(alias)
    parts: list[sql.Composable] = []
    if capsule.entity_ids:
        parts.append(
            sql.SQL("{}.company_id = ANY({}::text[])").format(t, sql.Literal(capsule.entity_ids))
        )
    if capsule.location_ids:
        parts.append(
            sql.SQL("{}.location_id = ANY({}::text[])").format(t, sql.Literal(capsule.location_ids))
        )
    if capsule.limits_checklists:
        parts.append(
            sql.SQL(
                "({t}.checklist_id = ANY({k}::text[]) OR {t}.department_ids && {d}::text[]"
                " OR {t}.checklist_tag_ids && {g}::text[])"
            ).format(
                t=t,
                k=sql.Literal(capsule.checklist_ids),
                d=sql.Literal(capsule.department_ids),
                g=sql.Literal(capsule.checklist_tag_ids),
            )
        )
    if not parts:
        return sql.SQL("TRUE")
    return sql.SQL("({})").format(sql.SQL(" AND ").join(parts))


def scope_sql(capsules: Sequence[GrantCapsule], alias: str) -> sql.Composable:
    """The union of the capsules' scopes; no capsule means nothing is visible."""
    if not capsules:
        return sql.SQL("FALSE")
    return sql.SQL("({})").format(sql.SQL(" OR ").join(capsule_sql(c, alias) for c in capsules))


async def tagged_locations(
    transport: Transport | None, tenant_id: str, tag_ids: Sequence[str]
) -> list[str]:
    """Ids of the locations carrying any of the tags, archived ones included (their audits still
    count in past periods)."""
    found: list[str] = []
    after = None
    while True:
        page = await call(
            transport,
            "platform",
            "locations",
            tenant_id,
            tag_ids=list(tag_ids),
            status="all",
            after=after,
            limit=LOCATIONS_PAGE,
        )
        found.extend(loc["id"] for loc in page["locations"])
        after = page.get("next")
        if not after:
            return found


async def include_in_progress(cur: AsyncCursor) -> bool:
    """The tenant's setting (FR-007-05); off until an admin turns it on."""
    await cur.execute("SELECT include_in_progress FROM analytics.settings")
    row = await cur.fetchone()
    return bool(row and row["include_in_progress"])


def audit_where(
    capsules: Sequence[GrantCapsule],
    filters: Filters,
    *,
    alias: str = "a",
    tag_location_ids: Sequence[str] | None = None,
    in_progress: bool = False,
) -> sql.Composable:
    """Rows of `audit_facts` (as `alias`) inside the scope and the filters.

    `in_progress` counts audits in progress, and audits pending approval, too (volume figures
    when the setting is on); score figures always pass False, which leaves both out.
    `tag_location_ids` is the resolution of the location tag filter (None when no tag is chosen).
    """
    t = sql.Identifier(alias)
    parts: list[sql.Composable] = [
        scope_sql(capsules, alias),
        sql.SQL("{}.audit_date BETWEEN {} AND {}").format(
            t, sql.Literal(filters.date_from), sql.Literal(filters.date_to)
        ),
    ]
    if not in_progress:
        parts.append(sql.SQL("{}.status = 'submitted'").format(t))
        # 009 FR-009-04: an audit pending approval never counts in scores, and counts in volume
        # figures only with audits in progress (the tenant's setting).
        parts.append(
            sql.SQL(
                "NOT EXISTS (SELECT 1 FROM analytics.approval_states s"
                " WHERE s.tenant_id = {t}.tenant_id AND s.audit_id = {t}.audit_id"
                " AND s.status = 'pending')"
            ).format(t=t)
        )
    for column, ids in (
        ("company_id", filters.company_ids),
        ("checklist_id", filters.checklist_ids),
        ("location_id", filters.location_ids),
        ("person_seen_id", filters.person_seen_ids),
    ):
        if ids:
            parts.append(
                sql.SQL("{}.{} = ANY({}::text[])").format(
                    t, sql.Identifier(column), sql.Literal(list(ids))
                )
            )
    if tag_location_ids is not None:
        parts.append(
            sql.SQL("{}.location_id = ANY({}::text[])").format(
                t, sql.Literal(list(tag_location_ids))
            )
        )
    for field in filters.fields:
        parts.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM analytics.audit_fields f WHERE f.tenant_id = {t}.tenant_id"
                " AND f.audit_id = {t}.audit_id AND f.field_id = {fid}"
                " AND lower(f.value_text) = ANY({vals}::text[]))"
            ).format(
                t=t,
                fid=sql.Literal(field.field_id),
                vals=sql.Literal([v.lower() for v in field.values]),
            )
        )
    if filters.failed_only:
        parts.append(sql.SQL("{}.failed_count > 0").format(t))
    return sql.SQL(" AND ").join(parts)


async def resolve_where(
    cur: AsyncCursor,
    transport: Transport | None,
    tenant_id: str,
    capsules: Sequence[GrantCapsule],
    filters: Filters,
    *,
    alias: str = "a",
    scores: bool = False,
) -> sql.Composable:
    """`audit_where` with the location tags resolved and the in progress setting read.
    `scores` excludes audits in progress whatever the setting (FR-007-05)."""
    tagged = None
    if filters.location_tag_ids:
        tagged = await tagged_locations(transport, tenant_id, filters.location_tag_ids)
    in_progress = False if scores else await include_in_progress(cur)
    return audit_where(
        capsules, filters, alias=alias, tag_location_ids=tagged, in_progress=in_progress
    )
