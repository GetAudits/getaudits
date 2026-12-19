"""Missed occurrence notices (feature 006 T3; 006 plan A13; FR-006-34).

`missed_notified_at` marks an occurrence whose `occurrence.changed` (reason `missed`) was sent, so
the timed sweeper sends it once. `schedules.tenants_with_missed(now)` tells the sweeper which
tenants have occurrences that became missed in the last 24 hours and were not sent yet; like
`tenants_to_extend` (0004) it returns tenant ids only, runs as the no-login role `schedules_job`,
and reads only the columns it needs. The sweep itself runs in each tenant's own transaction as
`schedules_app`.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("ALTER TABLE schedules.occurrences ADD COLUMN missed_notified_at timestamptz")
    op.execute(
        "CREATE INDEX occurrences_missed_pending ON schedules.occurrences (ends_at)"
        " WHERE status = 1 AND missed_notified_at IS NULL"
    )
    op.execute("GRANT SELECT (id, late_minutes) ON schedules.schedules TO schedules_job")
    op.execute(
        "GRANT SELECT (tenant_id, schedule_id, status, ends_at, missed_notified_at)"
        " ON schedules.occurrences TO schedules_job"
    )
    op.execute(
        "CREATE POLICY missed_job_lists_tenants ON schedules.occurrences"
        " FOR SELECT TO schedules_job USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION schedules.tenants_with_missed(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT o.tenant_id FROM schedules.occurrences o
          JOIN schedules.schedules s ON s.id = o.schedule_id
          WHERE o.status = 1 AND o.missed_notified_at IS NULL
            AND o.ends_at <= p_now
            AND o.ends_at + make_interval(mins => s.late_minutes) <= p_now
            AND o.ends_at + make_interval(mins => s.late_minutes) > p_now - interval '24 hours'
          ORDER BY o.tenant_id
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION schedules.tenants_with_missed(timestamptz) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION schedules.tenants_with_missed(timestamptz) TO schedules_app"
    )
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change (as in 0004).
    op.execute("GRANT CREATE ON SCHEMA schedules TO schedules_job")
    op.execute("ALTER FUNCTION schedules.tenants_with_missed(timestamptz) OWNER TO schedules_job")
    op.execute("REVOKE CREATE ON SCHEMA schedules FROM schedules_job")


def downgrade() -> None:
    op.execute("ALTER FUNCTION schedules.tenants_with_missed(timestamptz) OWNER TO schedules_owner")
    op.execute("SET LOCAL ROLE schedules_owner")
    op.execute("DROP FUNCTION schedules.tenants_with_missed(timestamptz)")
    op.execute("DROP POLICY missed_job_lists_tenants ON schedules.occurrences")
    op.execute(
        "REVOKE SELECT (tenant_id, schedule_id, status, ends_at, missed_notified_at)"
        " ON schedules.occurrences FROM schedules_job"
    )
    op.execute("REVOKE SELECT (id, late_minutes) ON schedules.schedules FROM schedules_job")
    op.execute("DROP INDEX schedules.occurrences_missed_pending")
    op.execute("ALTER TABLE schedules.occurrences DROP COLUMN missed_notified_at")
    op.execute("RESET ROLE")
