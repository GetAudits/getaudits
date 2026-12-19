"""Daily extension (004 T8; plan module `extend.py`; BR-004-01).

Every active schedule whose horizon is short of 90 days ahead gets occurrences up to the new
horizon. Running twice adds nothing.
"""

from datetime import date, timedelta

from getaudits_schedules.extend import extend

from .conftest import NOW
from .test_occurrence_actions import daily
from .test_schedules_api import occurrences


def test_extends_to_the_new_horizon_once(api, tenant, db_rows, in_tenant):
    created = daily(api, tenant)
    before = occurrences(db_rows, tenant, created["id"])
    assert max(r["slot_date"] for r in before) == date(2027, 4, 6)
    later = NOW + timedelta(days=10)
    assert in_tenant(tenant, lambda cur: extend(cur, later)) == 1
    after = occurrences(db_rows, tenant, created["id"])
    assert max(r["slot_date"] for r in after) == date(2027, 4, 16)
    assert len(after) == len(before) + 10
    horizon = db_rows(
        tenant, "SELECT horizon_until FROM schedules.schedules WHERE id = %s", (created["id"],)
    )[0]["horizon_until"]
    assert horizon == date(2027, 4, 16)
    assert in_tenant(tenant, lambda cur: extend(cur, later)) == 0
    assert len(occurrences(db_rows, tenant, created["id"])) == len(after)


def test_archived_and_ended_schedules_are_left_alone(api, tenant, db_rows, in_tenant):
    archived = daily(api, tenant)
    api.client.post(
        f"/api/schedules/schedules/{archived['id']}/archive", headers=api.as_user(tenant)
    )
    ended = daily(
        api, tenant, rule={"kind": "daily", "start": "2027-01-07", "end": "count", "count": 3}
    )
    later = NOW + timedelta(days=10)
    count_before = len(occurrences(db_rows, tenant, ended["id"]))
    assert in_tenant(tenant, lambda cur: extend(cur, later)) == 1, "only the ended one is checked"
    assert len(occurrences(db_rows, tenant, ended["id"])) == count_before
