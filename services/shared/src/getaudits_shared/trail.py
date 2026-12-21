"""The audit trail feed (009 T16; FR-009-21; AC-009-07; plan A11).

Every row a service adds to its `activity_log` becomes one entry in the platform's audit trail.
A trigger on the log does it in the same transaction as the change, so no writer can forget it:

- in a module service, the trigger adds an `activity.recorded` event to the service's outbox; the
  relay publishes it and the platform consumer stores it (`platform.audit_trail`);
- in the platform, the trigger writes `platform.audit_trail` directly.

The entry carries who, which module, the record's type, id and reference, the action and the
time. Its summary is the names of the fields that changed, never their values, so free text
about people does not travel. The event id is derived from the log row's id, so the backfill and
the trigger can never send one row twice, and the platform keeps each row once.

`source_upgrade_sql` and `platform_upgrade_sql` give the statements a service's migration runs
as a user that is a member of the schema's owner role. Each also copies the rows already in the
log, once: the owner lifts the forced row security on the two tables for that one statement,
inside the migration's transaction, and puts it back before the transaction ends.
"""

from __future__ import annotations

import re

KIND = "activity.recorded"
# Where a record's human reference is found, first match wins (report numbers, codes, names).
REFERENCE_KEYS = ("reportNo", "reportNumber", "reference", "code", "name", "title")
MAX_REFERENCE = 200
MAX_SUMMARY = 30

_NAME = re.compile(r"^[a-z][a-z_]{0,30}$")


def _check(schema: str) -> str:
    if not _NAME.fullmatch(schema):
        raise ValueError(f"not a valid schema name: {schema!r}")
    return schema


def _object(expr: str) -> str:
    return f"(CASE WHEN jsonb_typeof({expr}) = 'object' THEN {expr} ELSE '{{}}'::jsonb END)"


def reference_sql(row: str) -> str:
    """The record's reference from the log row's after, then before values, or null."""
    after, before = _object(f"{row}.after"), _object(f"{row}.before")
    picks = [
        f"NULLIF({side} ->> '{key}', '')" for side in (after, before) for key in REFERENCE_KEYS
    ]
    return f"left(coalesce({', '.join(picks)}), {MAX_REFERENCE})"


def summary_sql(row: str) -> str:
    """The names of the fields that changed, in name order, at most MAX_SUMMARY."""
    after, before = _object(f"{row}.after"), _object(f"{row}.before")
    return (
        # The row alias comes from this module's own callers, never from a request.
        "(SELECT coalesce(jsonb_agg(k ORDER BY k), '[]'::jsonb) FROM ("  # noqa: S608
        f" SELECT k FROM (SELECT jsonb_object_keys({after}) AS k"
        f" UNION SELECT jsonb_object_keys({before})) keys"
        f" WHERE ({after} -> k) IS DISTINCT FROM ({before} -> k)"
        f" ORDER BY k LIMIT {MAX_SUMMARY}) changed)"
    )


def payload_sql(row: str, module: str) -> str:
    """The event's data (and the platform row's columns) from one log row, as jsonb."""
    module = _check(module)
    return (
        "jsonb_build_object("
        f"'activity_id', {row}.id, 'user_id', {row}.user_id,"
        f" 'user_name', to_jsonb({row}) ->> 'user_name', 'module', '{module}',"
        f" 'record_type', {row}.entity_type, 'record_id', {row}.entity_id,"
        f" 'reference', {reference_sql(row)}, 'action', {row}.action, 'at', {row}.at,"
        f" 'summary', {summary_sql(row)})"
    )


def _event_sql(row: str, schema: str) -> str:
    return (
        f"jsonb_build_object('id', md5('trail:' || {row}.id), 'kind', '{KIND}',"
        f" 'tenant_id', {row}.tenant_id, 'at', {row}.at, 'producer', '{schema}',"
        f" 'data', {payload_sql(row, schema)})"
    )


def source_upgrade_sql(schema: str) -> list[str]:
    """A module service: the log's trigger feeds the outbox; existing rows are sent once."""
    schema = _check(schema)
    insert = (
        f"INSERT INTO {schema}.outbox (id, tenant_id, kind, data, created_at)"
        f" SELECT md5('trail:' || r.id), r.tenant_id, '{KIND}', {_event_sql('r', schema)}, r.at"
    )
    return [
        f"ALTER TABLE {schema}.activity_log NO FORCE ROW LEVEL SECURITY",
        f"ALTER TABLE {schema}.outbox NO FORCE ROW LEVEL SECURITY",
        f"{insert} FROM {schema}.activity_log r ON CONFLICT (id) DO NOTHING",
        f"ALTER TABLE {schema}.outbox FORCE ROW LEVEL SECURITY",
        f"ALTER TABLE {schema}.activity_log FORCE ROW LEVEL SECURITY",
        f"""
        CREATE FUNCTION {schema}.activity_to_trail() RETURNS trigger
          LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
          {insert} FROM (SELECT NEW.*) r;
          RETURN NULL;
        END $$
        """,
        f"CREATE TRIGGER activity_to_trail AFTER INSERT ON {schema}.activity_log"
        f" FOR EACH ROW EXECUTE FUNCTION {schema}.activity_to_trail()",
    ]


def source_downgrade_sql(schema: str) -> list[str]:
    schema = _check(schema)
    return [
        f"DROP TRIGGER activity_to_trail ON {schema}.activity_log",
        f"DROP FUNCTION {schema}.activity_to_trail()",
    ]


TRAIL_COLUMNS = (
    "tenant_id, module, id, at, user_id, user_name, record_type, record_id, reference, action,"
    " summary"
)


def trail_values_sql(payload: str, tenant: str) -> str:
    """The audit_trail columns from a payload jsonb expression (event data or a log row's)."""
    return (
        f"{tenant}, {payload} ->> 'module', {payload} ->> 'activity_id',"
        f" ({payload} ->> 'at')::timestamptz, {payload} ->> 'user_id',"
        f" left({payload} ->> 'user_name', 200), {payload} ->> 'record_type',"
        f" {payload} ->> 'record_id', {payload} ->> 'reference', {payload} ->> 'action',"
        f" coalesce({payload} -> 'summary', '[]'::jsonb)"
    )


def platform_upgrade_sql() -> list[str]:
    """The platform: its log's trigger writes the trail directly; existing rows copied once."""
    payload = payload_sql("r", "platform")
    insert = (
        f"INSERT INTO platform.audit_trail ({TRAIL_COLUMNS})"
        f" SELECT {trail_values_sql('p.d', 'r.tenant_id')}"
    )
    source = f"CROSS JOIN LATERAL (SELECT {payload} AS d) p"
    return [
        "ALTER TABLE platform.activity_log NO FORCE ROW LEVEL SECURITY",
        "ALTER TABLE platform.audit_trail NO FORCE ROW LEVEL SECURITY",
        f"{insert} FROM platform.activity_log r {source} ON CONFLICT DO NOTHING",
        "ALTER TABLE platform.audit_trail FORCE ROW LEVEL SECURITY",
        "ALTER TABLE platform.activity_log FORCE ROW LEVEL SECURITY",
        f"""
        CREATE FUNCTION platform.activity_to_trail() RETURNS trigger
          LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
          {insert} FROM (SELECT NEW.*) r {source} ON CONFLICT DO NOTHING;
          RETURN NULL;
        END $$
        """,
        "CREATE TRIGGER activity_to_trail AFTER INSERT ON platform.activity_log"
        " FOR EACH ROW EXECUTE FUNCTION platform.activity_to_trail()",
    ]


def platform_downgrade_sql() -> list[str]:
    return [
        "DROP TRIGGER activity_to_trail ON platform.activity_log",
        "DROP FUNCTION platform.activity_to_trail()",
    ]
