"""Filter bar options (007 T17; FR-007-01, 03).

The companies, checklists and locations of the audits the user may see (any date, any status),
the location tags of those locations (from the platform; left out with `unavailable` when it
cannot be reached) and the custom field values answered on those audits. Taken from the analytics
copies rather than the platform and forms lists, which need configuration permissions many
analytics users do not have, and so that a list offers only what has data.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError
from psycopg import sql
from pydantic import Field

from getaudits_analytics.access import ACTIONS_FEATURE, ACTIONS_VIEW, VIEW, Context
from getaudits_analytics.internal import call
from getaudits_analytics.routes.actions import ACTIONS_FROM, action_capsule_sql
from getaudits_analytics.routes.common import Camel
from getaudits_analytics.scope import LOCATIONS_PAGE, scope_sql

router = APIRouter(tags=["options"])

MAX_FIELD_VALUES = 100


class NamedChoice(Camel):
    id: str
    name: str | None


class LocationChoice(Camel):
    id: str
    name: str | None
    company_id: str


class FieldChoice(Camel):
    id: str
    name: str | None
    values: list[str]


class Options(Camel):
    companies: list[NamedChoice]
    checklists: list[NamedChoice]
    locations: list[LocationChoice]
    location_tags: list[NamedChoice]
    fields: list[FieldChoice]
    unavailable: list[str]
    # 007 T20: the auditors of the user's audits (performance analysis, incident reporter) and,
    # with action access, the assignees and priorities of the user's actions (action plan).
    auditors: list[NamedChoice] = Field(default_factory=list)
    assignees: list[NamedChoice] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    # 009 T21 (FR-009-26): the people seen on the user's audits.
    people_seen: list[NamedChoice] = Field(default_factory=list)


@router.get(
    "/options",
    response_model=Options,
    response_model_by_alias=True,
    summary="What the filter bar offers, inside the user's access (FR-007-01, 03)",
)
async def options(ctx: Context, request: Request) -> Options:
    scope = scope_sql(ctx.require(VIEW), "a")
    cur = ctx.cur

    async def pairs(id_col: str, name_col: str) -> list[NamedChoice]:
        await cur.execute(
            sql.SQL(
                "SELECT DISTINCT ON (a.{id}) a.{id} AS id, a.{name} AS name"
                " FROM analytics.audit_facts a WHERE {scope} ORDER BY a.{id}, a.changed_at DESC"
            ).format(id=sql.Identifier(id_col), name=sql.Identifier(name_col), scope=scope)
        )
        rows = await cur.fetchall()
        return sorted(
            (NamedChoice(id=r["id"], name=r["name"]) for r in rows),
            key=lambda c: ((c.name or "").lower(), c.id),
        )

    companies = await pairs("company_id", "company_name")
    checklists = await pairs("checklist_id", "checklist_name")
    await cur.execute(
        sql.SQL(
            "SELECT DISTINCT ON (a.location_id) a.location_id AS id, a.location_name AS name,"
            " a.company_id FROM analytics.audit_facts a WHERE {scope}"
            " ORDER BY a.location_id, a.changed_at DESC"
        ).format(scope=scope)
    )
    locations = sorted(
        (LocationChoice(**r) for r in await cur.fetchall()),
        key=lambda c: ((c.name or "").lower(), c.id),
    )
    await cur.execute(
        sql.SQL(
            # the name copied on the newest audit, as for companies, checklists and locations
            "SELECT f.field_id,"
            " (array_agg(f.field_name ORDER BY a.changed_at DESC, a.audit_id DESC))[1] AS name,"
            " array_agg(DISTINCT f.value_text) AS vals"
            " FROM analytics.audit_fields f JOIN analytics.audit_facts a"
            " ON a.tenant_id = f.tenant_id AND a.audit_id = f.audit_id"
            " WHERE {scope} GROUP BY f.field_id"
        ).format(scope=scope)
    )
    fields = []
    for r in await cur.fetchall():
        values: dict[str, str] = {}
        for v in sorted(r["vals"] or [], key=lambda x: (x.lower(), x)):
            values.setdefault(v.lower(), v)  # one entry per value, whatever the case
        fields.append(
            FieldChoice(
                id=r["field_id"], name=r["name"], values=list(values.values())[:MAX_FIELD_VALUES]
            )
        )
    fields.sort(key=lambda f: ((f.name or "").lower(), f.id))

    unavailable: list[str] = []
    tags: dict[str, str] = {}
    visible = {loc.id for loc in locations}
    try:
        after = None
        while True:
            page = await call(
                request.app.state.platform,
                "platform",
                "locations",
                ctx.tenant_id,
                status="all",
                after=after,
                limit=LOCATIONS_PAGE,
            )
            for loc in page["locations"]:
                if loc["id"] in visible:
                    for tag in loc.get("tags") or []:
                        tags[tag["id"]] = tag["label"]
            after = page.get("next")
            if not after:
                break
    except ApiError:
        unavailable.append("platform")
        tags = {}
    location_tags = sorted(
        (NamedChoice(id=i, name=n) for i, n in tags.items()),
        key=lambda c: ((c.name or "").lower(), c.id),
    )
    await cur.execute(
        sql.SQL(
            "SELECT DISTINCT ON (a.auditor_id) a.auditor_id AS id, a.auditor_name AS name"
            " FROM analytics.audit_facts a WHERE {scope} AND a.auditor_id IS NOT NULL"
            " ORDER BY a.auditor_id, a.changed_at DESC"
        ).format(scope=scope)
    )
    auditors = sorted(
        (NamedChoice(**r) for r in await cur.fetchall()),
        key=lambda c: ((c.name or "").lower(), c.id),
    )
    assignees: list[NamedChoice] = []
    priorities: list[str] = []
    action_capsules = ctx.capsules(ACTIONS_VIEW, ACTIONS_FEATURE)
    if action_capsules:
        action_scope = sql.SQL("NOT f.archived AND ({})").format(
            sql.SQL(" OR ").join(action_capsule_sql(c) for c in action_capsules)
        )
        await cur.execute(
            sql.SQL(
                "SELECT DISTINCT ON (x.id) x.id, x.name FROM {src},"
                " unnest(f.assignee_ids, f.assignee_names) AS x(id, name)"
                " WHERE {where} AND x.id IS NOT NULL ORDER BY x.id, f.changed_at DESC"
            ).format(src=ACTIONS_FROM, where=action_scope)
        )
        assignees = sorted(
            (NamedChoice(**r) for r in await cur.fetchall()),
            key=lambda c: ((c.name or "").lower(), c.id),
        )
        await cur.execute(
            sql.SQL(
                "SELECT DISTINCT f.priority FROM {src} WHERE {where} AND f.priority IS NOT NULL"
            ).format(src=ACTIONS_FROM, where=action_scope)
        )
        priorities = sorted((r["priority"] for r in await cur.fetchall()), key=str.lower)
    await cur.execute(
        sql.SQL(
            "SELECT DISTINCT ON (a.person_seen_id) a.person_seen_id AS id,"
            " a.person_seen_name AS name FROM analytics.audit_facts a"
            " WHERE a.person_seen_id IS NOT NULL AND {scope}"
            " ORDER BY a.person_seen_id, a.changed_at DESC"
        ).format(scope=scope)
    )
    people_seen = sorted(
        (NamedChoice(id=r["id"], name=r["name"]) for r in await cur.fetchall()),
        key=lambda c: ((c.name or "").lower(), c.id),
    )
    return Options(
        people_seen=people_seen,
        auditors=auditors,
        assignees=assignees,
        priorities=priorities,
        companies=companies,
        checklists=checklists,
        locations=locations,
        location_tags=location_tags,
        fields=fields,
        unavailable=unavailable,
    )
