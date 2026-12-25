"""Count failed sign-ins by address (feature 026 T2; FR-026-06).

`sign_in_failures` holds one row per address and kind of attempt: a keyed hash of the address
(never the address itself), when its window began and how many attempts failed in it. A new window
reuses the row, so the table grows only with the number of addresses.

It belongs to no tenant: a failed sign-in happens before anyone is known. So `platform_app` has no
rights on the table at all, row-level security is forced with a policy for the owner only, and the
service reaches it through one function, `platform.sign_in_failures_add`, which adds to one
address's count and returns it. Nothing else can be read or listed.

Revision ID: 0022
Revises: 0021
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

FUNCTION = "platform.sign_in_failures_add(text, text, integer, integer)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.sign_in_failures ("
        " kind text NOT NULL CHECK (kind IN ('password', 'code', 'address')),"
        " address_hash char(64) NOT NULL CHECK (address_hash ~ '^[0-9a-f]{64}$'),"
        " since timestamptz NOT NULL,"
        " failures integer NOT NULL CHECK (failures >= 0),"
        " PRIMARY KEY (kind, address_hash))"
    )
    op.execute("ALTER TABLE platform.sign_in_failures ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.sign_in_failures FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY owner_counts ON platform.sign_in_failures TO platform_owner"
        " USING (true) WITH CHECK (true)"
    )
    # The schema's default rights would let the service read the table.
    op.execute("REVOKE ALL ON platform.sign_in_failures FROM PUBLIC, platform_app")
    op.execute(
        """
        CREATE FUNCTION platform.sign_in_failures_add(
            p_kind text, p_address_hash text, p_add integer, p_window_seconds integer)
          RETURNS integer
          LANGUAGE plpgsql VOLATILE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE
          v_start timestamptz := now() - make_interval(secs => p_window_seconds);
          v_count integer;
        BEGIN
          IF p_add = 0 THEN
            SELECT f.failures INTO v_count FROM platform.sign_in_failures f
             WHERE f.kind = p_kind AND f.address_hash = p_address_hash AND f.since > v_start;
            RETURN coalesce(v_count, 0);
          END IF;
          INSERT INTO platform.sign_in_failures AS f (kind, address_hash, since, failures)
          VALUES (p_kind, p_address_hash, now(), p_add)
          ON CONFLICT (kind, address_hash) DO UPDATE SET
            failures = CASE WHEN f.since > v_start THEN f.failures ELSE 0 END + excluded.failures,
            since = CASE WHEN f.since > v_start THEN f.since ELSE excluded.since END
          RETURNING f.failures INTO v_count;
          RETURN v_count;
        END
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(f"DROP FUNCTION {FUNCTION}")
    op.execute("DROP TABLE platform.sign_in_failures")
    op.execute("RESET ROLE")
