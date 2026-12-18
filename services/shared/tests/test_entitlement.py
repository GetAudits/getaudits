import pytest
from getaudits_shared.entitlement import (
    Capsule,
    Entitlement,
    allows_action,
    allows_company,
    allows_location,
    visible_company_ids,
)

C1, C2 = "c1", "c2"
L1, L2, L3 = "l1", "l2", "l3"
ALL = {C1: [L1, L2], C2: [L3]}
FULL = frozenset({"FULL"})
ADMIN_GRANTS = {
    "feat:companies": frozenset({"company:portal:view", "company:portal:edit"}),
    "feat:locations": frozenset({"location:portal:view"}),
}


def cap(**kw) -> Capsule:
    kw.setdefault("licence_types", FULL)
    kw.setdefault("grants", ADMIN_GRANTS)
    return Capsule(**kw)


def ent(*capsules: Capsule, tier: str = "FULL") -> Entitlement:
    return Entitlement.from_capsules(capsules, licence_type=tier)


def test_empty_lists_mean_all():
    e = ent(cap())
    assert visible_company_ids(e, ALL) == [C1, C2]
    assert allows_location(e, C1, L2)
    assert allows_location(e, C2, L3)


def test_location_only_capsule():
    e = ent(cap(location_ids=frozenset({L1})))
    assert visible_company_ids(e, ALL) == [C1]  # C1 holds L1
    assert allows_location(e, C1, L1)
    assert not allows_location(e, C1, L2)
    assert not allows_location(e, C2, L3)


def test_company_only_capsule():
    e = ent(cap(entity_ids=frozenset({C2})))
    assert visible_company_ids(e, ALL) == [C2]
    assert allows_location(e, C2, L3)
    assert not allows_location(e, C1, L1)


def test_entity_and_location_both_set():
    e = ent(cap(entity_ids=frozenset({C1}), location_ids=frozenset({L1})))
    assert allows_location(e, C1, L1)
    assert not allows_location(e, C1, L2)
    assert not allows_location(e, C2, L1)


def test_two_capsules_union():
    e = ent(cap(location_ids=frozenset({L1})), cap(location_ids=frozenset({L3})))
    assert visible_company_ids(e, ALL) == [C1, C2]
    assert allows_location(e, C1, L1)
    assert allows_location(e, C2, L3)
    assert not allows_location(e, C1, L2)


def test_no_capsules_means_nothing():
    e = ent()
    assert visible_company_ids(e, ALL) == []
    assert not allows_location(e, C1, L1)
    assert not allows_action(e, "feat:companies", "company:portal:view")


@pytest.mark.parametrize(
    ("tier", "visible"),
    [("FULL", True), ("LITE", False), ("GUEST", False)],
)
def test_tier_ceiling(tier, visible):
    e = ent(cap(), tier=tier)
    assert allows_company(e, C1) is visible
    assert allows_action(e, "feat:companies", "company:portal:view") is visible


def test_empty_tier_set_counts_for_nobody():
    assert not allows_company(ent(cap(licence_types=frozenset())), C1)


@pytest.mark.parametrize(
    ("feature", "action", "expected"),
    [
        ("feat:companies", "company:portal:view", True),
        ("feat:companies", "company:portal:edit", True),
        ("feat:companies", "company:portal:archive", False),
        ("feat:locations", "company:portal:view", False),
        ("feat:locations", "location:portal:view", True),
        ("feat:audits", "audit:portal:skip", False),
    ],
)
def test_action_allowed_or_denied(feature, action, expected):
    assert allows_action(ent(cap()), feature, action) is expected


def test_action_and_scope_must_come_from_the_same_capsule():
    a = cap(location_ids=frozenset({L1}))  # grants the action, scope L1 only
    b = cap(location_ids=frozenset({L2}), grants={})  # scope L2, no action
    e = ent(a, b)
    assert allows_action(e, "feat:locations", "location:portal:view", company_id=C1, location_id=L1)
    assert not allows_action(
        e, "feat:locations", "location:portal:view", company_id=C1, location_id=L2
    )
    assert allows_location(e, C1, L2)  # visible, but no action there


def test_company_target_for_action():
    e = ent(cap(entity_ids=frozenset({C1})))
    assert allows_action(e, "feat:companies", "company:portal:view", company_id=C1)
    assert not allows_action(e, "feat:companies", "company:portal:view", company_id=C2)


def test_location_target_needs_company():
    with pytest.raises(ValueError, match="company_id"):
        allows_action(ent(cap()), "feat:locations", "location:portal:view", location_id=L1)
