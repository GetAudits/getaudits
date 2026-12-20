"""Scope and filters as SQL over the fact rows (007 T9; FR-007-01, 03, 05; plan A7;
AC-007-01, AC-007-12)."""

from datetime import UTC, date, datetime
from typing import Any

from getaudits_analytics.filters import FieldFilter, Filters
from getaudits_analytics.scope import resolve_where
from getaudits_shared.access_grant import GrantCapsule
from getaudits_shared.ids import new_id
from psycopg import sql

AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
JANUARY = Filters(date_from=date(2027, 1, 1), date_to=date(2027, 1, 31))
COMPANY, OTHER_COMPANY = "a" * 32, "9" * 32
SITE_1, SITE_2, SITE_3 = "b" * 32, "c" * 32, "d" * 32
CHECKLIST = "e" * 32
VIEW = {"feat:analytics": ["analytics:portal:view"]}


def capsule(**limits: Any) -> GrantCapsule:
    return GrantCapsule(policy_id="p" * 32, grants=VIEW, **limits)


class Platform:
    """The platform internal `locations` read, paged by two to prove paging is followed."""

    def __init__(self, tagged: dict[str, list[str]]) -> None:
        self.tagged = tagged
        self.calls: list[dict] = []

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        assert op == "locations" and args["status"] == "all"
        self.calls.append(args)
        ids = sorted({i for t in args["tag_ids"] for i in self.tagged.get(t, [])})
        after = args.get("after") or ""
        page = [i for i in ids if i > after][:2]
        more = len([i for i in ids if i > after]) > 2
        return {"locations": [{"id": i} for i in page], "next": page[-1] if more else None}


def add_audit(
    db_rows,
    tenant: str,
    location: str,
    *,
    status: str = "submitted",
    percentage: float | None = 80,
    company: str = COMPANY,
    audit_date: str = "2027-01-06",
    failed: int = 0,
    tags: list[str] | None = None,
) -> str:
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " location_id, checklist_id, checklist_tag_ids, audit_date, time_zone, submitted_at,"
        " percentage, failed_count, changed_at) VALUES (%s, %s, %s, 'AUD-1', %s, %s, %s, %s,"
        " %s, 'Asia/Kolkata', %s, %s, %s, %s)",
        (
            tenant,
            audit_id,
            status,
            company,
            location,
            CHECKLIST,
            tags or [],
            audit_date,
            AT if status == "submitted" else None,
            percentage if status == "submitted" else None,
            failed,
            AT,
        ),
    )
    return audit_id


def add_field(db_rows, tenant: str, audit_id: str, field_id: str, value: str) -> None:
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_fields (tenant_id, audit_id, field_id, field_name,"
        " value_text) VALUES (%s, %s, %s, 'Rating', %s)",
        (tenant, audit_id, field_id, value),
    )


def set_in_progress(db_rows, tenant: str, on: bool) -> None:
    db_rows(
        tenant,
        "INSERT INTO analytics.settings (tenant_id, include_in_progress) VALUES (%s, %s)"
        " ON CONFLICT (tenant_id) DO UPDATE SET include_in_progress = excluded.include_in_progress",
        (tenant, on),
    )


def select(
    in_tenant,
    tenant: str,
    capsules: list[GrantCapsule],
    filters: Filters = JANUARY,
    *,
    platform: Platform | None = None,
    scores: bool = False,
) -> dict:
    async def run(cur):
        where = await resolve_where(cur, platform, tenant, capsules, filters, scores=scores)
        await cur.execute(
            sql.SQL(
                "SELECT count(*) AS n, avg(a.percentage) AS avg,"
                " array_agg(a.audit_id ORDER BY a.audit_id) AS ids"
                " FROM analytics.audit_facts a WHERE {}"
            ).format(where)
        )
        return await cur.fetchone()

    return in_tenant(tenant, run)


def test_ac_007_01_only_audits_in_scope_count(in_tenant, db_rows, tenant):
    one = add_audit(db_rows, tenant, SITE_1)
    two = add_audit(db_rows, tenant, SITE_2)
    add_audit(db_rows, tenant, SITE_3)
    lite = [capsule(location_ids=[SITE_1, SITE_2])]
    row = select(in_tenant, tenant, lite)
    assert row["n"] == 2 and row["ids"] == sorted([one, two])


def test_a_filter_never_widens_the_scope(in_tenant, db_rows, tenant):
    add_audit(db_rows, tenant, SITE_3)
    lite = [capsule(location_ids=[SITE_1])]
    filters = Filters(JANUARY.date_from, JANUARY.date_to, location_ids=(SITE_3,))
    assert select(in_tenant, tenant, lite, filters)["n"] == 0


def test_capsules_combine_as_a_union_and_no_capsule_sees_nothing(in_tenant, db_rows, tenant):
    add_audit(db_rows, tenant, SITE_1)
    add_audit(db_rows, tenant, SITE_2, company=OTHER_COMPANY)
    add_audit(db_rows, tenant, SITE_3)
    union = [capsule(location_ids=[SITE_1]), capsule(entity_ids=[OTHER_COMPANY])]
    assert select(in_tenant, tenant, union)["n"] == 2
    assert select(in_tenant, tenant, [capsule()])["n"] == 3
    assert select(in_tenant, tenant, [])["n"] == 0


def test_checklist_tags_of_the_audit_reach_it(in_tenant, db_rows, tenant):
    tag = "f" * 32
    add_audit(db_rows, tenant, SITE_1, tags=[tag])
    add_audit(db_rows, tenant, SITE_2)
    assert select(in_tenant, tenant, [capsule(checklist_tag_ids=[tag])])["n"] == 1


def test_ac_007_12_in_progress_counts_in_volume_but_not_in_scores(in_tenant, db_rows, tenant):
    add_audit(db_rows, tenant, SITE_1, percentage=60)
    add_audit(db_rows, tenant, SITE_2, percentage=100)
    add_audit(db_rows, tenant, SITE_3, status="in_progress")
    everyone = [capsule()]
    # Off by default: only submitted audits count.
    assert select(in_tenant, tenant, everyone)["n"] == 2
    set_in_progress(db_rows, tenant, True)
    assert select(in_tenant, tenant, everyone)["n"] == 3
    scores = select(in_tenant, tenant, everyone, scores=True)
    assert scores["n"] == 2 and float(scores["avg"]) == 80


def test_period_is_whole_audit_dates(in_tenant, db_rows, tenant):
    add_audit(db_rows, tenant, SITE_1, audit_date="2027-01-01")
    add_audit(db_rows, tenant, SITE_1, audit_date="2027-01-31")
    add_audit(db_rows, tenant, SITE_1, audit_date="2027-02-01")
    assert select(in_tenant, tenant, [capsule()])["n"] == 2


def test_location_tags_resolve_through_the_platform(in_tenant, db_rows, tenant):
    tag_a, tag_b = "1" * 32, "2" * 32
    for site in (SITE_1, SITE_2, SITE_3):
        add_audit(db_rows, tenant, site)
    platform = Platform({tag_a: [SITE_1, SITE_2], tag_b: [SITE_3]})
    tagged = Filters(JANUARY.date_from, JANUARY.date_to, location_tag_ids=(tag_a,))
    assert select(in_tenant, tenant, [capsule()], tagged, platform=platform)["n"] == 2
    # A tag on no location matches nothing rather than everything.
    none = Filters(JANUARY.date_from, JANUARY.date_to, location_tag_ids=("3" * 32,))
    assert select(in_tenant, tenant, [capsule()], none, platform=Platform({}))["n"] == 0
    # Three locations come back in two pages; both are read.
    platform = Platform({tag_a: [SITE_1, SITE_2], tag_b: [SITE_3]})
    both = Filters(JANUARY.date_from, JANUARY.date_to, location_tag_ids=(tag_a, tag_b))
    assert select(in_tenant, tenant, [capsule()], both, platform=platform)["n"] == 3
    assert len(platform.calls) == 2


def test_custom_field_values_match_any_value_and_every_field(in_tenant, db_rows, tenant):
    rating, region = "5" * 32, "6" * 32
    one = add_audit(db_rows, tenant, SITE_1)
    two = add_audit(db_rows, tenant, SITE_2)
    add_audit(db_rows, tenant, SITE_3)
    add_field(db_rows, tenant, one, rating, "5 stars")
    add_field(db_rows, tenant, one, region, "North")
    add_field(db_rows, tenant, two, rating, "4 stars")
    either = Filters(
        JANUARY.date_from, JANUARY.date_to, fields=(FieldFilter(rating, ("5 STARS", "4 stars")),)
    )
    assert select(in_tenant, tenant, [capsule()], either)["ids"] == sorted([one, two])
    both = Filters(
        JANUARY.date_from,
        JANUARY.date_to,
        fields=(FieldFilter(rating, ("5 stars", "4 stars")), FieldFilter(region, ("north",))),
    )
    assert select(in_tenant, tenant, [capsule()], both)["ids"] == [one]


def test_failed_only_keeps_audits_with_a_failed_answer(in_tenant, db_rows, tenant):
    failed = add_audit(db_rows, tenant, SITE_1, failed=2)
    add_audit(db_rows, tenant, SITE_2)
    filters = Filters(JANUARY.date_from, JANUARY.date_to, failed_only=True)
    assert select(in_tenant, tenant, [capsule()], filters)["ids"] == [failed]


def _approval(in_tenant, tenant, audit, approval, outcome=None, at=AT) -> None:
    from getaudits_analytics.facts import apply_approval
    from getaudits_shared.events import Event

    event = Event(
        id=new_id(),
        kind="approval.decided" if outcome else "approval.started",
        tenant_id=tenant,
        at=at,
        producer="workflows",
        data={
            "approval_id": approval,
            "kind": "audit",
            "record_id": audit,
            **({"outcome": outcome} if outcome else {"change": "started"}),
        },
    )
    in_tenant(tenant, lambda cur: apply_approval(cur, event))


def test_pending_approval_is_out_of_scores_and_counts_only_with_in_progress(
    in_tenant, db_rows, tenant
):
    """009 FR-009-04: a held audit is out of scores; in volume only with in progress on."""
    add_audit(db_rows, tenant, SITE_1, percentage=60)
    held = add_audit(db_rows, tenant, SITE_2, percentage=100)
    approval = new_id()
    _approval(in_tenant, tenant, held, approval)
    everyone = [capsule()]
    assert select(in_tenant, tenant, everyone)["n"] == 1
    set_in_progress(db_rows, tenant, True)
    assert select(in_tenant, tenant, everyone)["n"] == 2
    scores = select(in_tenant, tenant, everyone, scores=True)
    assert scores["n"] == 1 and float(scores["avg"]) == 60
    # A late level event never undoes the end of the approval.
    _approval(in_tenant, tenant, held, approval, "approved")
    _approval(in_tenant, tenant, held, approval)
    scores = select(in_tenant, tenant, everyone, scores=True)
    assert scores["n"] == 2 and float(scores["avg"]) == 80
    # A later approval of the same audit holds it again; an older one's events do not.
    newer = new_id()
    _approval(in_tenant, tenant, held, newer, at=AT.replace(hour=13))
    _approval(in_tenant, tenant, held, approval, "approved")
    assert select(in_tenant, tenant, everyone, scores=True)["n"] == 1
