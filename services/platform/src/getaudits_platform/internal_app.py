"""Platform internal function: people for notifications and reports (006 T2; plan A4, A20),
places and custom fields for actions (006 T7).

Only the reports, notifications and actions functions may invoke it (spec Q2); it is never part
of the API. Operations run in the caller's tenant as `platform_app`, so row-level security keeps
every lookup inside that tenant.

- `recipients`: `users`, `roles`, and `location_id` with `hierarchy_level` (a hierarchy type id:
  the people placed on the location's node, or on its ancestor, of that type). Returns active
  people with a current licence, each once, as `{id, name, email}` in name order.
- `user`: one person, `{id, name, email, active}`; refused with `not_found` when not in the tenant.
- `place`: a location with its company and time zone; `custom_fields`: definitions by id.
- `get_started_done` (008 plan A7, for forms): marks the tenant's get started page done once.
- `locations` (007 plan A6, for analytics): `ids`, `tag_ids`, `status` (active, archived, all),
  `after` and `limit` (up to 5,000); each with code, name, company, time zone, tags (catalogue id
  and label) and whether it is active; `next` is the last id when the page was full. Each also
  has its `region` (009 T11): the node of the tenant's analytics spine type at or above the
  location's node, as `{id, name}`, or null.
- `team` (009 plan A9, for analytics): managers, the active people with at least one active
  direct report (`reports_to_user_id`), each as `{id, name, region, teamIds}` in name order;
  `region` is the spine node at or above the manager's node, and `teamIds` their direct reports.
- `users_without_role` (009 T12, configuration health): active people with no active role, as
  `{"users": [{id, name}]}` in name order, at most 500.
- `governance` (009 plan A10, for audits): `{captureAtStart, captureAtCompletion, stampPhotos,
  galleryPhotoDetails, accuracyMeters, dateFormat}`, the defaults when nothing is stored.
- `sign_in_rules` (009 T29, plan A17, for Cognito's pre-authentication trigger): `{passwordSignIn,
  mobileSignIn}`, the tenant's sign-in methods.
- `redeem_sign_in_proof` (009 T29, plan A17, for Cognito's verify trigger): `email` and `proof`;
  `{"right": true}` only for the person's live one-time proof, which it uses up. A wrong proof
  answers `{"right": false}` rather than a refusal, so the used answer is kept.
- `may_invite`, `staff_invite`, `join_person`, `join_staff`, `join_company` (033 plan, ADR-007, for
  joining): who may be invited, and the person who joins. See `joining.py`.

    uvicorn getaudits_platform.internal_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from fastapi import FastAPI
from getaudits_shared.internal import InternalRefusal, create_internal_app
from psycopg import AsyncCursor
from pydantic.alias_generators import to_camel

from getaudits_platform import mobile_codes
from getaudits_platform.governance import audit_fields, read_governance
from getaudits_platform.joining import JoiningConfig, joining_ops
from getaudits_platform.repo.tags import label as tag_label
from getaudits_platform.settings import InternalSettings, identity_from, sign_up_from

_ID = re.compile(r"^[0-9a-f]{32}$")
MAX_IDS = 500


def _ids(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key) or []
    if not isinstance(value, list) or len(value) > MAX_IDS:
        raise InternalRefusal("invalid_request", f"{key} must be a list of at most {MAX_IDS} ids.")
    if not all(isinstance(v, str) and _ID.match(v) for v in value):
        raise InternalRefusal("invalid_request", f"{key} must hold 32 character ids.")
    return sorted(set(value))


def _one_id(args: dict[str, Any], key: str, *, required: bool) -> str | None:
    value = args.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not _ID.match(value):
        raise InternalRefusal("invalid_request", f"{key} must be a 32 character id.")
    return value


async def recipients(cur: AsyncCursor, args: dict[str, Any]) -> list[dict[str, Any]]:
    users, roles = _ids(args, "users"), _ids(args, "roles")
    location = _one_id(args, "location_id", required=False)
    level = _one_id(args, "hierarchy_level", required=False)
    if level is not None and location is None:
        raise InternalRefusal("invalid_request", "hierarchy_level needs a location_id.")
    await cur.execute(
        "SELECT DISTINCT u.id, u.name, u.email FROM platform.users u"
        " WHERE u.status = 1"
        " AND (u.licence_expires_at IS NULL OR u.licence_expires_at > now()) AND ("
        "   u.id = ANY(%(users)s)"
        "   OR EXISTS (SELECT 1 FROM platform.user_roles ur"
        "     JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
        "     WHERE ur.user_id = u.id AND ur.role_id = ANY(%(roles)s))"
        "   OR (%(level)s::char(32) IS NOT NULL AND u.hierarchy_node_id IN ("
        "     SELECT a.id FROM platform.locations l"
        "     JOIN platform.hierarchy_nodes n ON n.id = l.hierarchy_node_id"
        "     JOIN platform.hierarchy_nodes a"
        "       ON position('/' || a.id || '/' IN n.path) > 0"
        "      AND a.hierarchy_type_id = %(level)s AND a.status = 1"
        "     WHERE l.id = %(location)s)))"
        " ORDER BY u.name, u.id",
        {"users": users, "roles": roles, "level": level, "location": location},
    )
    return [{"id": r["id"], "name": r["name"], "email": r["email"]} for r in await cur.fetchall()]


async def user(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    user_id = _one_id(args, "user_id", required=True)
    # 009 T3: the manager and the active roles too, for approval workflows that name the
    # submitter's manager or limit to submitter roles (FR-009-02).
    await cur.execute(
        "SELECT u.id, u.name, u.email, u.reports_to_user_id, (u.status = 1 AND"
        " (u.licence_expires_at IS NULL OR u.licence_expires_at > now())) AS active,"
        " ARRAY(SELECT ur.role_id FROM platform.user_roles ur"
        "   JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
        "   WHERE ur.user_id = u.id ORDER BY ur.role_id) AS role_ids"
        " FROM platform.users u WHERE u.id = %s",
        (user_id,),
    )
    row = await cur.fetchone()
    if row is None:
        raise InternalRefusal("not_found", "No such user.")
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "active": row["active"],
        "manager_id": row["reports_to_user_id"],
        "role_ids": [str(r) for r in row["role_ids"]],
    }


async def place(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """A location with its company, time zone and address (006 T7: names an action copies at
    raise; T19: the report header)."""
    location_id = _one_id(args, "location_id", required=True)
    await cur.execute(
        "SELECT l.id, l.name, l.code, l.time_zone, l.street, l.city, l.state, l.postcode,"
        " l.country, c.id AS company_id, c.name AS company_name,"
        " (l.status = 1 AND c.status = 1) AS active FROM platform.locations l"
        " JOIN platform.companies c ON c.id = l.company_id WHERE l.id = %s",
        (location_id,),
    )
    row = await cur.fetchone()
    if row is None:
        raise InternalRefusal("not_found", "No such location.")
    return {
        "location_id": row["id"],
        "location_name": row["name"],
        "location_code": row["code"],
        "company_id": row["company_id"],
        "company_name": row["company_name"],
        "time_zone": row["time_zone"],
        "active": row["active"],
        "address": {k: row[k] for k in ("street", "city", "state", "postcode", "country")},
    }


async def custom_fields(cur: AsyncCursor, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Custom field definitions by id (006 T7: actions checks the values a raiser gives).

    Ids that are not in the tenant are left out; archived fields come back with `active` false.
    """
    ids = _ids(args, "ids")
    await cur.execute(
        "SELECT id, field_name, coalesce(nullif(btrim(display_name), ''), field_name) AS label,"
        " field_type, options, mandatory, status = 1 AS active FROM platform.custom_fields"
        " WHERE id = ANY(%s) ORDER BY id",
        (ids,),
    )
    return [
        {
            "id": r["id"],
            "label": r["label"],
            "field_type": r["field_type"],
            "options": list(r["options"]),
            "mandatory": r["mandatory"],
            "active": r["active"],
        }
        for r in await cur.fetchall()
    ]


async def audience(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """A broadcast's audience (006 T25; FR-006-39): active people with a current licence who hold
    one of the roles or sit on a chosen location's node or one above it; neither list means
    everyone. With `user_id`, only that person, so the answer says whether they are in it."""
    roles, locations = _ids(args, "roles"), _ids(args, "location_ids")
    one = _one_id(args, "user_id", required=False)
    await cur.execute(
        "SELECT u.id FROM platform.users u"
        " WHERE u.status = 1"
        " AND (u.licence_expires_at IS NULL OR u.licence_expires_at > now())"
        " AND (%(one)s::char(32) IS NULL OR u.id = %(one)s)"
        " AND ((cardinality(%(roles)s::text[]) = 0 AND cardinality(%(locations)s::text[]) = 0)"
        "   OR EXISTS (SELECT 1 FROM platform.user_roles ur"
        "     JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
        "     WHERE ur.user_id = u.id AND ur.role_id = ANY(%(roles)s))"
        "   OR EXISTS (SELECT 1 FROM platform.locations l"
        "     JOIN platform.hierarchy_nodes n ON n.id = l.hierarchy_node_id"
        "     WHERE l.id = ANY(%(locations)s)"
        "       AND position('/' || u.hierarchy_node_id || '/' IN n.path) > 0))"
        " ORDER BY u.id",
        {"one": one, "roles": roles, "locations": locations},
    )
    ids = [r["id"] for r in await cur.fetchall()]
    return {"user_ids": ids, "count": len(ids)}


MAX_LOCATIONS = 5000
# The node of the analytics spine type at or above a node `{node}`: an ancestor's path is a prefix
# of the node's path (the root's path is '/', a prefix of every path; CodeAnt on #412).
SPINE_OF = (
    "LEFT JOIN LATERAL (SELECT s.id, s.name FROM platform.hierarchy_nodes s"
    " JOIN platform.hierarchy_types st ON st.id = s.hierarchy_type_id AND st.is_analytics_spine"
    " JOIN platform.hierarchy_nodes n ON n.id = {node}"
    " WHERE s.status = 1 AND starts_with(n.path, s.path)"
    " ORDER BY length(s.path) DESC LIMIT 1) {alias} ON true"
)


def _region(row: dict[str, Any]) -> dict[str, str] | None:
    return {"id": row["region_id"], "name": row["region_name"]} if row["region_id"] else None


LOCATION_STATUS = {"active": "l.status = 1", "archived": "l.status <> 1", "all": "true"}


async def locations(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """007 plan A6: a tenant's locations for analytics, paged by id."""
    status = args.get("status", "all")
    if status not in LOCATION_STATUS:
        raise InternalRefusal("invalid_request", "status must be active, archived or all.")
    limit = args.get("limit", MAX_LOCATIONS)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LOCATIONS:
        raise InternalRefusal("invalid_request", f"limit must be 1 to {MAX_LOCATIONS}.")
    after = _one_id(args, "after", required=False) or ""
    ids = _ids(args, "ids") if args.get("ids") is not None else None
    tag_ids = _ids(args, "tag_ids") if args.get("tag_ids") is not None else None
    await cur.execute(
        "SELECT t.id, t.name, c.name AS category FROM platform.tags t"
        " JOIN platform.tag_categories c ON c.id = t.category_id"
    )
    by_label = {tag_label(r["category"], r["name"]): r["id"] for r in await cur.fetchall()}
    wanted = None
    if tag_ids is not None:
        wanted = [label for label, tid in by_label.items() if tid in set(tag_ids)]
    await cur.execute(
        "SELECT l.id, l.code, l.name, l.time_zone, l.tags, c.id AS company_id,"  # noqa: S608  (status from a fixed map)
        " c.name AS company_name, (l.status = 1 AND c.status = 1) AS active,"
        " r.id AS region_id, r.name AS region_name"
        " FROM platform.locations l JOIN platform.companies c ON c.id = l.company_id "
        + SPINE_OF.format(node="l.hierarchy_node_id", alias="r")
        + f" WHERE {LOCATION_STATUS[status]} AND l.id > %(after)s"
        " AND (%(ids)s::text[] IS NULL OR l.id = ANY(%(ids)s::text[]))"
        " AND (%(tags)s::text[] IS NULL OR l.tags && %(tags)s::text[])"
        " ORDER BY l.id LIMIT %(limit)s",
        {"after": after, "ids": ids, "tags": wanted, "limit": limit},
    )
    rows = await cur.fetchall()
    return {
        "locations": [
            {
                "id": r["id"],
                "code": r["code"],
                "name": r["name"],
                "companyId": r["company_id"],
                "companyName": r["company_name"],
                "timeZone": r["time_zone"],
                "tags": [{"id": by_label[t], "label": t} for t in r["tags"] if t in by_label],
                "active": r["active"],
                "region": _region(r),
            }
            for r in rows
        ],
        "next": rows[-1]["id"] if len(rows) == limit else None,
    }


async def get_started_done(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """008 plan A7: forms marks get started done on the first publish or template use; a
    tenant already done is left as it was."""
    user_id = _one_id(args, "user_id", required=True)
    await cur.execute(
        "UPDATE platform.tenants SET get_started_done_at = now(), get_started_done_by = %s,"
        " updated_at = now() WHERE get_started_done_at IS NULL RETURNING id",
        (user_id,),
    )
    changed = await cur.fetchone() is not None
    return {"done": True, "changed": changed}


async def team(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """009 plan A9: managers and their direct reports, for the management view."""
    await cur.execute(
        "SELECT m.id, m.name, r.id AS region_id, r.name AS region_name,"  # noqa: S608 (fixed text)
        " array_agg(u.id ORDER BY u.id) AS team_ids"
        " FROM platform.users m"
        " JOIN platform.users u ON u.reports_to_user_id = m.id AND u.status = 1 "
        + SPINE_OF.format(node="m.hierarchy_node_id", alias="r")
        + " WHERE m.status = 1"
        " GROUP BY m.id, m.name, r.id, r.name ORDER BY m.name, m.id"
    )
    return {
        "managers": [
            {"id": r["id"], "name": r["name"], "region": _region(r), "teamIds": r["team_ids"]}
            for r in await cur.fetchall()
        ]
    }


MAX_WITHOUT_ROLE = 500


async def users_without_role(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    await cur.execute(
        "SELECT u.id, u.name FROM platform.users u WHERE u.status = 1 AND NOT EXISTS ("
        " SELECT 1 FROM platform.user_roles ur JOIN platform.roles r"
        " ON r.id = ur.role_id AND r.status = 1 WHERE ur.user_id = u.id)"
        " ORDER BY lower(u.name), u.id LIMIT %s",
        (MAX_WITHOUT_ROLE,),
    )
    return {"users": [{"id": r["id"], "name": r["name"]} for r in await cur.fetchall()]}


async def governance(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    """009 plan A10: the capture rules audits apply at start and submit, and the date format."""
    settings = await read_governance(cur)
    return {to_camel(k): v for k, v in audit_fields(settings).items()}


async def sign_in_rules(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    settings = await read_governance(cur)
    return {
        "passwordSignIn": bool(settings["password_sign_in"]),
        "mobileSignIn": bool(settings["mobile_sign_in"]),
    }


async def redeem_sign_in_proof(cur: AsyncCursor, args: dict[str, Any]) -> dict[str, Any]:
    email, proof = args.get("email"), args.get("proof")
    if not isinstance(email, str) or not isinstance(proof, str) or not email:
        raise InternalRefusal("invalid_args", "email and proof are required")
    await cur.execute(
        "SELECT id FROM platform.users WHERE lower(email) = lower(%s) AND status = 1",
        (email,),
    )
    row = await cur.fetchone()
    if row is None:
        return {"right": False}
    phone = await mobile_codes.check(cur, user_id=row["id"], purpose="proof", answer=proof)
    return {"right": phone is not None}


OPS = {
    "get_started_done": get_started_done,
    "locations": locations,
    "recipients": recipients,
    "user": user,
    "place": place,
    "custom_fields": custom_fields,
    "audience": audience,
    "team": team,
    "users_without_role": users_without_role,
    "governance": governance,
    "sign_in_rules": sign_in_rules,
    "redeem_sign_in_proof": redeem_sign_in_proof,
}


@lru_cache(maxsize=1)
def _joining_config() -> JoiningConfig:
    settings = InternalSettings()
    return JoiningConfig(identity_from(settings), sign_up_from(settings), settings.staff_tenant)


def create_platform_internal_app(
    joining: Callable[[], JoiningConfig] = _joining_config, **kwargs: Any
) -> FastAPI:
    return create_internal_app("platform", {**OPS, **joining_ops(joining)}, **kwargs)


app = create_platform_internal_app()
