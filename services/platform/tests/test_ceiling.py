"""Grant ceiling (feature 002 T4; FR-002-27, FR-002-28; AC-002-11, 12, 14; research R7)."""

from getaudits_platform.ceiling import (
    ALL,
    Caller,
    Checklists,
    Requested,
    Scope,
    Violation,
    check_grant,
    check_role,
)
from getaudits_shared.entitlement import Capsule, Entitlement, allows_action

DEPT = "feat:departments"
VIEW, CREATE, EDIT = (f"department:portal:{v}" for v in ("view", "create", "edit"))
C1, C2 = "c1" * 16, "c2" * 16
L1, L2, L3 = "l1" * 16, "l2" * 16, "l3" * 16
COMPANY_OF = {L1: C1, L2: C1, L3: C2}
TIERS = frozenset({"FULL"})


def capsule(actions, *, companies=(), locations=()) -> Capsule:
    return Capsule(
        entity_ids=frozenset(companies),
        location_ids=frozenset(locations),
        licence_types=TIERS,
        grants={DEPT: frozenset(actions)},
    )


def caller(*capsules: Capsule, licence: str = "FULL", owner: bool = False) -> Caller:
    return Caller(
        entitlement=Entitlement(licence_type=licence, capsules=tuple(capsules)),
        licence_type=licence,
        is_owner=owner,
    )


def requested(actions, scope: Scope, tier: str = "FULL") -> Requested:
    return Requested(tier=tier, grants={DEPT: frozenset(actions)}, scope=scope)


def check(c: Caller, r: Requested, existing: Requested | None = None) -> list[Violation]:
    return check_grant(c, r, company_of=COMPANY_OF, existing=existing)


def test_owner_grants_anything():
    assert check(caller(owner=True), requested({VIEW, CREATE, EDIT}, Scope())) == []


def test_tier_above_the_callers_licence_is_refused():
    c = caller(capsule({VIEW}), licence="LITE")
    out = check(c, requested({VIEW}, Scope(company_ids=frozenset({C1})), tier="FULL"))
    assert Violation("licence", "FULL", None, None, "above_your_licence") in out


def test_one_company_admin_can_grant_that_company_only():
    c = caller(capsule({VIEW, CREATE, EDIT}, companies={C1}))
    assert check(c, requested({VIEW}, Scope(company_ids=frozenset({C1})))) == []
    assert check(c, requested({VIEW}, Scope(company_ids=frozenset({C2})))) == [
        Violation(DEPT, VIEW, C2, ALL, "above_your_access")
    ]


def test_all_companies_needs_an_unrestricted_capsule():
    listed = caller(capsule({VIEW}, companies={C1, C2}))
    assert check(listed, requested({VIEW}, Scope())) == [
        Violation(DEPT, VIEW, ALL, ALL, "above_your_access")
    ]
    assert check(caller(capsule({VIEW})), requested({VIEW}, Scope())) == []


def test_a_level_above_the_callers_own_is_refused():
    c = caller(capsule({VIEW}))
    out = check(c, requested({VIEW, CREATE}, Scope()))
    assert out == [Violation(DEPT, CREATE, ALL, ALL, "above_your_access")]


def test_parts_already_in_the_set_may_stay_or_be_lowered_but_not_raised():
    c = caller(capsule({VIEW}))
    existing = requested({VIEW, CREATE, EDIT}, Scope())
    assert check(c, requested({VIEW, CREATE, EDIT}, Scope()), existing) == []  # unchanged
    assert check(c, requested({VIEW}, Scope()), existing) == []  # lowered
    wider = requested({VIEW, CREATE}, Scope(company_ids=frozenset({C1})))
    narrow_existing = requested({VIEW}, Scope(company_ids=frozenset({C1})))
    assert check(caller(capsule(set(), companies={C1})), wider, narrow_existing) == [
        Violation(DEPT, CREATE, C1, ALL, "above_your_access")
    ]


def test_capsules_for_different_companies_cover_one_request_together():
    c = caller(capsule({VIEW}, companies={C1}), capsule({VIEW}, companies={C2}))
    assert check(c, requested({VIEW}, Scope(company_ids=frozenset({C1, C2})))) == []


def test_location_restricted_caller_cannot_grant_the_whole_company():
    c = caller(capsule({VIEW}, locations={L1}))
    assert check(c, requested({VIEW}, Scope(location_ids=frozenset({L1})))) == []
    assert check(c, requested({VIEW}, Scope(company_ids=frozenset({C1})))) == [
        Violation(DEPT, VIEW, C1, ALL, "above_your_access")
    ]


def test_dynamic_selection_allowed_only_while_every_member_is_inside():
    c = caller(capsule({VIEW}, companies={C1}))
    inside = Scope(dynamic_location_ids=frozenset({L1, L2}))
    assert check(c, requested({VIEW}, inside)) == []
    spills = Scope(dynamic_location_ids=frozenset({L1, L3}))
    assert check(c, requested({VIEW}, spills)) == [
        Violation(DEPT, VIEW, C2, L3, "above_your_access")
    ]


def test_assigning_a_role_needs_every_set_inside_the_callers_access():
    c = caller(capsule({VIEW}, companies={C1}))
    fine = requested({VIEW}, Scope(company_ids=frozenset({C1})))
    beyond = requested({VIEW}, Scope(company_ids=frozenset({C2})))
    assert check_role(c, [fine], company_of=COMPANY_OF) == []
    assert check_role(c, [fine, beyond], company_of=COMPANY_OF) == [
        Violation(DEPT, VIEW, C2, ALL, "above_your_access")
    ]


def test_each_set_applies_only_to_its_own_departments():
    """AC-002-14: set A edits department 1, set B views department 2."""
    d1, d2 = "d1" * 16, "d2" * 16
    set_a = Capsule(
        department_ids=frozenset({d1}), licence_types=TIERS, grants={DEPT: frozenset({VIEW, EDIT})}
    )
    set_b = Capsule(
        department_ids=frozenset({d2}), licence_types=TIERS, grants={DEPT: frozenset({VIEW})}
    )
    ent = Entitlement(licence_type="FULL", capsules=(set_a, set_b))
    assert allows_action(ent, DEPT, EDIT, department_id=d1)
    assert not allows_action(ent, DEPT, EDIT, department_id=d2)
    assert allows_action(ent, DEPT, VIEW, department_id=d2)


def test_capsule_of_another_licence_tier_does_not_count():
    lite_only = Capsule(licence_types=frozenset({"LITE"}), grants={DEPT: frozenset({VIEW})})
    c = Caller(
        entitlement=Entitlement.from_capsules([lite_only], licence_type="FULL"),
        licence_type="FULL",
        is_owner=False,
    )
    assert check(c, requested({VIEW}, Scope())) == [
        Violation(DEPT, VIEW, ALL, ALL, "above_your_access")
    ]


# Checklist selections (002 plan A18): compared part by part, apart from places.
CHK = "feat:checklists"
CVIEW = "checklist:portal:view"
K1, K2 = "k1" * 16, "k2" * 16
D1, D2 = "d1" * 16, "d2" * 16
T1 = "t1" * 16


def checklist_capsule(*, ids=(), departments=(), tags=()) -> Capsule:
    return Capsule(
        checklist_ids=frozenset(ids),
        department_ids=frozenset(departments),
        checklist_tag_ids=frozenset(tags),
        licence_types=TIERS,
        grants={CHK: frozenset({CVIEW})},
    )


def checklist_request(*, ids=(), departments=(), tags=()) -> Requested:
    return Requested(
        tier="FULL",
        grants={CHK: frozenset({CVIEW})},
        checklists=Checklists(frozenset(ids), frozenset(departments), frozenset(tags)),
    )


def test_unlimited_caller_grants_any_checklist_selection():
    c = caller(checklist_capsule())
    assert check(c, checklist_request()) == []
    assert check(c, checklist_request(departments={D1}, tags={T1})) == []


def test_limited_caller_grants_only_within_each_part():
    c = caller(checklist_capsule(ids={K1}, departments={D1}))
    assert check(c, checklist_request(ids={K1})) == []
    assert check(c, checklist_request(departments={D1})) == []
    assert check(c, checklist_request(ids={K1}, departments={D1})) == []
    above = Violation(CHK, CVIEW, None, None, "above_your_checklists")
    assert check(c, checklist_request()) == [above]
    assert check(c, checklist_request(ids={K2})) == [above]
    assert check(c, checklist_request(departments={D2})) == [above]
    assert check(c, checklist_request(tags={T1})) == [above]


def test_kept_checklist_selection_passes_unchanged():
    c = caller(checklist_capsule(departments={D1}))
    existing = checklist_request(departments={D2})
    assert check(c, checklist_request(departments={D2}), existing=existing) == []
    assert check(c, checklist_request(departments={D2, D1}), existing=existing) != []


def test_checklist_selection_does_not_limit_other_rows():
    c = caller(capsule({VIEW}), checklist_capsule(departments={D1}))
    r = Requested(
        tier="FULL",
        grants={DEPT: frozenset({VIEW})},
        checklists=Checklists(departments=frozenset({D2})),
    )
    assert check(c, r) == []
