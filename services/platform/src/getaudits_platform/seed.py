"""Local and test seed: two tenants with companies, locations and users of several roles.

Runs as the owner role or a local superuser (never as `platform_app`), because tenant creation
calls `platform.seed_tenant_defaults`. Every value here is made up; nothing comes from recorded
accounts. Usage for the local stack:

    GETAUDITS_SEED_DATABASE_URL=postgresql://... python -m getaudits_platform.seed [PREFIX]

Auth subjects are `<prefix>-<a|b>-<admin|auditor|multi|scoped>` in lower case, so the fake
issuer can mint a token for each user.
"""

import json
import os
import sys
from typing import Any

import psycopg
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

from getaudits_platform.entitlements import FULL_SCOPE

SAMPLE_TAGS = ("demo", "north", "cold", "night")


def _set_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))


def create_tenant(conn: psycopg.Connection, *, name: str, code: str) -> str:
    """Insert a tenant and its defaults (hierarchy root, system roles and policies)."""
    tenant_id = new_id()
    with conn.transaction():
        _set_tenant(conn, tenant_id)
        conn.execute(
            "INSERT INTO platform.tenants (id, name, code) VALUES (%s, %s, %s)",
            (tenant_id, name, code),
        )
        conn.execute("SELECT platform.seed_tenant_defaults(%s)", (tenant_id,))
    return tenant_id


def _scope_grants(grants: dict[str, list[str]]) -> dict[str, Any]:
    return {
        feature: {"actionScopes": {a: dict(FULL_SCOPE) for a in actions}}
        for feature, actions in grants.items()
    }


def _seed_tenant(conn: psycopg.Connection, letter: str, prefix: str) -> dict[str, Any]:
    code = f"{prefix}{letter.upper()}"
    tenant_id = create_tenant(conn, name=f"Demo tenant {letter.upper()}", code=code)
    sub = f"{prefix.lower()}-{letter}"
    out: dict[str, Any] = {"tenant_id": tenant_id, "code": code, "users": {}}
    with conn.transaction():
        _set_tenant(conn, tenant_id)
        # Filter by tenant explicitly: a local superuser is not subject to row-level security.
        roles = dict(
            conn.execute(
                "SELECT name, id FROM platform.roles WHERE tenant_id = %s", (tenant_id,)
            ).fetchall()
        )
        root = conn.execute(
            "SELECT id FROM platform.hierarchy_nodes WHERE tenant_id = %s AND code = 'GLOBAL'",
            (tenant_id,),
        ).fetchone()[0]
        companies, locations = [], []
        sites = [("One", "Asia/Kolkata"), ("Two", "Europe/London")]
        for n, (label, zone) in enumerate(sites, start=1):
            cid, lid = new_id(), new_id()
            conn.execute(
                "INSERT INTO platform.companies (id, tenant_id, name, code, description)"
                " VALUES (%s, %s, %s, %s, %s)",
                (cid, tenant_id, f"Company {label} {letter.upper()}", f"{code}-CO-{n:05d}", None),
            )
            conn.execute(
                "INSERT INTO platform.locations (id, tenant_id, company_id, name, code, tags,"
                " city, country, time_zone, hierarchy_node_id)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    lid,
                    tenant_id,
                    cid,
                    f"Site {label} {letter.upper()}",
                    f"{code}-LOC-{n:05d}",
                    ["demo"],
                    f"City {label}",
                    "Demo",
                    zone,
                    root,
                ),
            )
            companies.append(cid)
            locations.append(lid)
        # Tags come from the catalogue (FR-002-35): list the demo labels there.
        category = new_id()
        conn.execute(
            "INSERT INTO platform.tag_categories (id, tenant_id, name)"
            " VALUES (%s, %s, 'Uncategorised')",
            (category, tenant_id),
        )
        for tag in SAMPLE_TAGS:
            conn.execute(
                "INSERT INTO platform.tags (id, tenant_id, category_id, name)"
                " VALUES (%s, %s, %s, %s)",
                (new_id(), tenant_id, category, tag),
            )
        for kind in ("company", "location"):
            conn.execute(
                "INSERT INTO platform.code_counters (tenant_id, kind, next_value)"
                " VALUES (%s, %s, %s)",
                (tenant_id, kind, len(sites) + 1),
            )
        # A custom policy limited to the first company: view and edit companies, view locations.
        policy_id, role_id = new_id(), new_id()
        payload = {
            "entityIds": [companies[0]],
            "departmentIds": [],
            "locationIds": [],
            "checklistIds": [],
            "flags": {},
            "policies": _scope_grants(
                {
                    "feat:companies": ["company:portal:view", "company:portal:edit"],
                    "feat:locations": ["location:portal:view"],
                }
            ),
        }
        conn.execute(
            "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
            " VALUES (%s, %s, 'Company One editor', 'LITE', %s)",
            (policy_id, tenant_id, Jsonb(payload)),
        )
        conn.execute(
            "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
            " VALUES (%s, %s, 'Company One editor', 'LITE')",
            (role_id, tenant_id),
        )
        conn.execute(
            "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)"
            " VALUES (%s, %s, %s)",
            (tenant_id, role_id, policy_id),
        )
        people = {
            "owner": ("FULL", [roles["Owner"]]),
            "admin": ("FULL", [roles["Admin"]]),
            "auditor": ("LITE", [roles["Auditor"]]),
            "multi": ("LITE", [roles["Auditor"], role_id]),
            "scoped": ("LITE", [role_id]),
        }
        for kind, (tier, role_ids) in people.items():
            uid = new_id()
            conn.execute(
                "INSERT INTO platform.users (id, tenant_id, auth_subject, name, email,"
                " licence_type, hierarchy_node_id, is_owner)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    uid,
                    tenant_id,
                    f"{sub}-{kind}",
                    f"Demo {kind} {letter.upper()}",
                    f"{kind}.{letter}@example.test",
                    tier,
                    root,
                    kind == "owner",
                ),
            )
            for rid in role_ids:
                conn.execute(
                    "INSERT INTO platform.user_roles (tenant_id, user_id, role_id)"
                    " VALUES (%s, %s, %s)",
                    (tenant_id, uid, rid),
                )
            out["users"][kind] = {"id": uid, "sub": f"{sub}-{kind}"}
        out.update(
            companies=companies,
            locations=locations,
            roles={**roles, "Company One editor": role_id},
            custom_policy=policy_id,
            root_node=root,
        )
    return out


def seed_demo(
    conninfo: str, prefix: str = "DEMO", letters: tuple[str, ...] = ("a", "b")
) -> dict[str, Any]:
    """Create tenants `<prefix>A`, `<prefix>B` (and any other `letters`) and return their ids
    and users."""
    with psycopg.connect(conninfo) as conn:
        return {letter: _seed_tenant(conn, letter, prefix) for letter in letters}


def main(argv: list[str]) -> int:
    url = os.environ.get("GETAUDITS_SEED_DATABASE_URL")
    if not url:
        print("GETAUDITS_SEED_DATABASE_URL must hold an owner or local superuser url.")
        return 2
    prefix = argv[1] if len(argv) > 1 else "DEMO"
    print(json.dumps(seed_demo(url, prefix), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
