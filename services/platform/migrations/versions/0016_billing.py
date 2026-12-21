"""Billing: plans, Razorpay subscriptions, payment events and billing profiles (feature 009 T18;
FR-009-22 to 24, 33; plan A12, A19, A20).

- tenant_plans: one row per tenant, the plan in force (from a confirmed payment or the support
  command `plan set`), its cycle and expiry, and whether renewals are failing. A tenant without a
  row has no plan expiry and is never read only.
- subscriptions: each Razorpay subscription a tenant started, with its status as Razorpay last
  reported it. Kept after it ends (Article 4).
- payment_events: each Razorpay webhook applied, once per event id; nothing changes or removes
  one.
- billing_profiles: the billing address and optional GSTIN sent with subscriptions for invoices.

Confirmed payments set seat limits, so `platform_app` may now add and change `licence_seats` (002
kept that to support commands). A NULL limit means no limit, as a missing row does, so the app
clears a limit without deleting anything (Article 4).

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
STATUSES = (
    "'created', 'authenticated', 'active', 'pending', 'halted', 'paused', 'cancelled',"
    " 'completed', 'expired'"
)
TABLES = ("tenant_plans", "subscriptions", "payment_events", "billing_profiles")


def _id(col: str) -> str:
    return ID.format(col=col)


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.subscriptions ("
        f" id {_id('id')} NOT NULL PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')} NOT NULL REFERENCES platform.tenants (id),"
        " provider_id text NOT NULL UNIQUE CHECK (length(provider_id) BETWEEN 1 AND 64),"
        " plan_code text NOT NULL, cycle text NOT NULL CHECK (cycle IN ('monthly', 'yearly')),"
        " full_licences integer NOT NULL CHECK (full_licences > 0),"
        f" status text NOT NULL CHECK (status IN ({STATUSES})),"
        " current_end timestamptz, checkout_url text NOT NULL DEFAULT '',"
        f" requested_by {_id('requested_by')},"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, requested_by) REFERENCES platform.users (tenant_id, id))"
    )
    op.execute(
        "CREATE TABLE platform.tenant_plans ("
        f" tenant_id {_id('tenant_id')} NOT NULL PRIMARY KEY REFERENCES platform.tenants (id),"
        " plan_code text NOT NULL CHECK (length(plan_code) BETWEEN 1 AND 60),"
        " cycle text CHECK (cycle IN ('monthly', 'yearly')),"
        " expires_at timestamptz,"
        " source text NOT NULL CHECK (source IN ('provider', 'support')),"
        f" subscription_id {_id('subscription_id')},"
        " payment_state text NOT NULL DEFAULT 'ok'"
        " CHECK (payment_state IN ('ok', 'failing', 'halted')),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        f" updated_by {_id('updated_by')},"
        " FOREIGN KEY (tenant_id, subscription_id)"
        " REFERENCES platform.subscriptions (tenant_id, id),"
        " FOREIGN KEY (tenant_id, updated_by) REFERENCES platform.users (tenant_id, id))"
    )
    op.execute(
        "CREATE TABLE platform.payment_events ("
        f" tenant_id {_id('tenant_id')} NOT NULL REFERENCES platform.tenants (id),"
        " event_id text NOT NULL CHECK (length(event_id) BETWEEN 1 AND 100),"
        " event text NOT NULL, provider_subscription_id text, payload jsonb NOT NULL,"
        " received_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, event_id))"
    )
    op.execute(
        "CREATE TABLE platform.billing_profiles ("
        f" tenant_id {_id('tenant_id')} NOT NULL PRIMARY KEY REFERENCES platform.tenants (id),"
        " legal_name text NOT NULL CHECK (length(legal_name) BETWEEN 1 AND 100),"
        " email text NOT NULL CHECK (length(email) BETWEEN 3 AND 254),"
        " address_line1 text NOT NULL CHECK (length(address_line1) BETWEEN 1 AND 200),"
        " address_line2 text CHECK (length(address_line2) <= 200),"
        " city text NOT NULL CHECK (length(city) BETWEEN 1 AND 100),"
        " state text NOT NULL CHECK (length(state) BETWEEN 1 AND 100),"
        " postcode text NOT NULL CHECK (postcode ~ '^[0-9A-Za-z -]{3,12}$'),"
        " country text NOT NULL DEFAULT 'IN' CHECK (country ~ '^[A-Z]{2}$'),"
        " gstin text CHECK (gstin ~ '^[0-9]{2}[A-Z0-9]{13}$'),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        f" updated_by {_id('updated_by')},"
        " FOREIGN KEY (tenant_id, updated_by) REFERENCES platform.users (tenant_id, id))"
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON platform.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.tenant_plans TO platform_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.subscriptions TO platform_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.billing_profiles TO platform_app")
    # Applied once and kept: the app adds events and never changes one.
    op.execute("GRANT SELECT, INSERT ON platform.payment_events TO platform_app")
    op.execute("ALTER TABLE platform.licence_seats ALTER COLUMN seats DROP NOT NULL")
    op.execute("GRANT INSERT, UPDATE ON platform.licence_seats TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("REVOKE INSERT, UPDATE ON platform.licence_seats FROM platform_app")
    op.execute("DELETE FROM platform.licence_seats WHERE seats IS NULL")
    op.execute("ALTER TABLE platform.licence_seats ALTER COLUMN seats SET NOT NULL")
    for table in ("billing_profiles", "payment_events", "tenant_plans", "subscriptions"):
        op.execute(f"DROP TABLE platform.{table}")
    op.execute("RESET ROLE")
