"""Audits scope from the access grant (005 T5; FR-005-31, FR-005-32; plan A7)."""

from datetime import UTC, datetime

import pytest
from getaudits_audits.access import CREATE, OTHERS, VIEW, AuditsContext, covers
from getaudits_shared.access_grant import GrantCapsule, GrantClaims
from getaudits_shared.errors import ApiError

ME, OTHER = "1" * 32, "2" * 32
CO, LOC, CL, DEPT, TAG = "c" * 32, "3" * 32, "d" * 32, "e" * 32, "f" * 32


def capsule(actions, **dims) -> GrantCapsule:
    return GrantCapsule(policy_id="p" * 32, grants={"feat:audits": list(actions)}, **dims)


def context(*capsules) -> AuditsContext:
    grant = GrantClaims(
        sub="s",
        tenant_id="a" * 32,
        user_id=ME,
        user_name="Ada",
        licence="FULL",
        service="audits",
        capsules=list(capsules),
    )
    return AuditsContext(grant, None, "r", datetime(2027, 1, 6, tzinfo=UTC))


def test_empty_dimensions_cover_everything():
    assert covers(capsule([VIEW]), CO, LOC, CL, [], [])


@pytest.mark.parametrize(
    ("dims", "ok"),
    [
        ({"entity_ids": [CO]}, True),
        ({"entity_ids": ["9" * 32]}, False),
        ({"location_ids": [LOC]}, True),
        ({"location_ids": ["9" * 32]}, False),
        ({"checklist_ids": [CL]}, True),
        ({"department_ids": [DEPT]}, True),
        ({"checklist_tag_ids": [TAG]}, True),
        ({"checklist_tag_ids": ["9" * 32]}, False),
    ],
)
def test_each_dimension_limits_scope(dims, ok):
    assert covers(capsule([VIEW], **dims), CO, LOC, CL, [DEPT], [TAG]) is ok


def test_require_covered_uses_a_capsule_with_the_action():
    ctx = context(capsule([VIEW]), capsule([CREATE], location_ids=["9" * 32]))
    with pytest.raises(ApiError) as err:
        ctx.require_covered(CREATE, CO, LOC, CL, [], [])
    assert err.value.code == "out_of_scope"
    with pytest.raises(ApiError) as err:
        ctx.require_covered("audit:portal:reopen", CO, LOC, CL, [], [])
    assert err.value.code == "forbidden"
    ctx.require_covered(VIEW, CO, LOC, CL, [], [])


def test_naming_another_auditor_needs_others():
    alone = context(capsule([CREATE]))
    alone.require_auditor(ME)
    with pytest.raises(ApiError) as err:
        alone.require_auditor(OTHER)
    assert err.value.code == "others_not_allowed"
    context(capsule([CREATE, OTHERS])).require_auditor(OTHER)


def test_visible_sql_is_own_only_without_others():
    alone = context(capsule([VIEW]))
    assert "auditor_id" in repr(alone.visible_sql(VIEW))
    lead = context(capsule([VIEW, OTHERS]))
    assert "auditor_id" not in repr(lead.visible_sql(VIEW))
    assert repr(context().visible_sql(VIEW)) == repr(context().visible_sql(VIEW))
    assert "FALSE" in repr(context().visible_sql(VIEW))
