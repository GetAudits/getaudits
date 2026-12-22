"""Operator provisioning: a new tenant with its defaults and its first Owner (feature 013).

A fresh stage has no tenant and no user, and the database is reachable only from inside the
stage's network, so the platform migration function runs this on request (an event with
`"action": "provision-tenant"`). It runs as the owner connection, because tenant creation calls
`platform.seed_tenant_defaults`.

The tenant, its defaults, its first company (named after the tenant, because the host lets nobody
in without a company in scope) and the Owner's user row are written in one transaction, and the
Owner's sign-in invite is sent before it commits: if the invite fails, nothing is kept and the
request can simply be repeated. A tenant code that already exists is refused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import psycopg
from getaudits_shared.ids import new_id
from getaudits_shared.timeutil import utc_now
from psycopg import sql
from psycopg.types.json import Jsonb

from getaudits_platform.identity import IdentityProvider

_CODE = re.compile(r"^[A-Z0-9]{2,20}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ProvisionError(ValueError):
    """The request is invalid or conflicts with what exists; `code` names the reason."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ProvisionRequest:
    name: str
    code: str
    owner_email: str
    owner_first_name: str
    owner_last_name: str

    @classmethod
    def from_event(cls, event: dict[str, Any]) -> ProvisionRequest:
        owner = event.get("owner")
        if not isinstance(owner, dict):
            raise ProvisionError("invalid", "owner must be an object with email and names")

        def text(source: dict[str, Any], key: str, limit: int) -> str:
            value = source.get(key)
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
                raise ProvisionError("invalid", f"{key} must be text of 1 to {limit} characters")
            return value.strip()

        request = cls(
            name=text(event, "name", 120),
            code=text(event, "code", 20).upper(),
            owner_email=text(owner, "email", 254).lower(),
            owner_first_name=text(owner, "first_name", 60),
            owner_last_name=text(owner, "last_name", 60),
        )
        if not _CODE.fullmatch(request.code):
            raise ProvisionError("invalid", "code must be 2 to 20 letters or digits")
        if not _EMAIL.fullmatch(request.owner_email):
            raise ProvisionError("invalid", "owner email is not an email address")
        return request


def provision_tenant(
    database_url: str, identity: IdentityProvider, request: ProvisionRequest
) -> dict[str, str]:
    """Create the tenant and its Owner; return their ids. Raises ProvisionError on a conflict."""
    with psycopg.connect(database_url) as conn, conn.transaction():
        taken = conn.execute(
            "SELECT 1 FROM platform.tenants WHERE code = %s", (request.code,)
        ).fetchone()
        if taken:
            raise ProvisionError("tenant_exists", f"a tenant with code {request.code} exists")
        tenant_id = new_id()
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        conn.execute(
            "INSERT INTO platform.tenants (id, name, code) VALUES (%s, %s, %s)",
            (tenant_id, request.name, request.code),
        )
        conn.execute("SELECT platform.seed_tenant_defaults(%s)", (tenant_id,))
        # Filter by tenant explicitly: the owner connection is not bound by row-level security.
        owner_role = conn.execute(
            "SELECT id FROM platform.roles WHERE tenant_id = %s AND name = 'Owner'", (tenant_id,)
        ).fetchone()
        root = conn.execute(
            "SELECT id FROM platform.hierarchy_nodes WHERE tenant_id = %s AND code = 'GLOBAL'",
            (tenant_id,),
        ).fetchone()
        if owner_role is None or root is None:
            raise ProvisionError("defaults_missing", "the tenant defaults have no Owner or root")
        user_id = new_id()
        # The invite comes last before the commit: a failed invite rolls everything back.
        subject = identity.invite(
            email=request.owner_email,
            first_name=request.owner_first_name,
            last_name=request.owner_last_name,
            tenant_id=tenant_id,
        )
        conn.execute(
            "INSERT INTO platform.users (id, tenant_id, auth_subject, name, email,"
            " licence_type, hierarchy_node_id, is_owner)"
            " VALUES (%s, %s, %s, %s, %s, 'FULL', %s, true)",
            (
                user_id,
                tenant_id,
                subject,
                f"{request.owner_first_name} {request.owner_last_name}",
                request.owner_email,
                root[0],
            ),
        )
        conn.execute(
            "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
            (tenant_id, user_id, owner_role[0]),
        )
        company_id = _first_company(conn, tenant_id, request, user_id)
    return {"tenant_id": tenant_id, "owner_user_id": user_id, "company_id": company_id}


def _first_company(
    conn: psycopg.Connection, tenant_id: str, request: ProvisionRequest, owner_id: str
) -> str:
    """The tenant's first company, coded like any other (`<tenant>-CO-00001`, plan A8), with
    its activity log row (constitution Article 5) in the Owner's name."""
    company_id = new_id()
    conn.execute(
        "INSERT INTO platform.code_counters (tenant_id, kind, next_value)"
        " VALUES (%s, 'company', 2)",
        (tenant_id,),
    )
    code = f"{request.code}-CO-00001"
    conn.execute(
        "INSERT INTO platform.companies (id, tenant_id, name, code) VALUES (%s, %s, %s, %s)",
        (company_id, tenant_id, request.name, code),
    )
    conn.execute(
        "INSERT INTO platform.activity_log"
        " (id, tenant_id, user_id, at, action, entity_type, entity_id, before, after, request_id)"
        " VALUES (%s, %s, %s, %s, 'create', 'company', %s, NULL, %s, NULL)",
        (
            new_id(),
            tenant_id,
            owner_id,
            utc_now(),
            company_id,
            Jsonb({"id": company_id, "name": request.name, "code": code, "status": 1}),
        ),
    )
    return company_id
