"""Keeping database roles free of powers they must never have, on a managed database.

A migration runs as the database's master user, which is not a superuser on a managed
PostgreSQL (RDS, Aurora). There, naming the superuser or bypass-RLS attribute in ALTER ROLE is
refused even to turn it off (only a superuser may change SUPERUSER; changing bypass-RLS needs it
too). So each power is removed on its own and only when the role holds it: on a healthy role
nothing runs, and a role that somehow gained a power loses it, or the migration fails loudly if
it may not remove it.
"""

from __future__ import annotations

import re

_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")


def harden_role(role: str, *, login: bool = True) -> str:
    """SQL that removes superuser, bypass-RLS, CREATEDB, CREATEROLE (and LOGIN when login=False)
    from an existing role: each one only if the role holds it, in its own ALTER ROLE."""
    if not _NAME.fullmatch(role):
        raise ValueError(f"not a role name: {role!r}")
    powers = [
        ("rolsuper", "NOSUPERUSER"),
        ("rolbypassrls", "NOBYPASSRLS"),
        ("rolcreatedb", "NOCREATEDB"),
        ("rolcreaterole", "NOCREATEROLE"),
    ]
    if not login:
        powers.append(("rolcanlogin", "NOLOGIN"))
    steps = " ".join(
        f"IF r.{column} THEN ALTER ROLE {role} {attr}; END IF;" for column, attr in powers
    )
    find = f"SELECT * INTO r FROM pg_roles WHERE rolname = '{role}'"  # noqa: S608 - role matched _NAME
    return f"DO $$ DECLARE r pg_roles%ROWTYPE; BEGIN {find}; IF FOUND THEN {steps} END IF; END $$"
