"""Grant ceiling (feature 002; FR-002-27, FR-002-28; research R7; plan A6).

An administrator can grant only access they hold. A requested permission set is broken into
units of (feature, action, company, location), where company or location may be `ALL`:

    (ALL, ALL)   every company, now and later
    (c, ALL)     the whole company c, every location now and later
    (c, l)       one location; dynamic selections (tag, hierarchy node) expand to their current
                 members, so they are allowed only while every member is inside the caller's data

A unit passes when at least one of the caller's usable capsules grants the action and covers it
("per company, most permissive wins": different capsules may cover different units). The Owner
passes everything. When an existing set is edited, units it already had pass unchanged, so a
caller may keep or lower parts above their own access but never raise them.

Checklist rows also carry a checklist selection (plan A18): specific ids, departments and tags,
none meaning every checklist. The platform cannot list a department's or tag's checklists (they
live in the forms service), so it compares part by part: a capsule granting the action passes the
selection when it has no checklist selection itself, or when every requested part is inside the
same part of its own selection. Other rows ignore the checklist selection.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from getaudits_shared.entitlement import Capsule, Entitlement

from getaudits_platform.entitlements import TIER_RANK
from getaudits_platform.features import CHECKLIST_FEATURES

ALL = "*"


@dataclass(frozen=True)
class Caller:
    entitlement: Entitlement
    licence_type: str
    is_owner: bool = False


@dataclass(frozen=True)
class Scope:
    """Data selection of one permission set. Empty company_ids and no locations means all."""

    company_ids: frozenset[str] = frozenset()
    location_ids: frozenset[str] = frozenset()
    dynamic_location_ids: frozenset[str] = frozenset()

    def units(self, company_of: Mapping[str, str]) -> set[tuple[str, str]]:
        locations = self.location_ids | self.dynamic_location_ids
        if locations:
            return {(company_of[loc], loc) for loc in locations if loc in company_of}
        if not self.company_ids:
            return {(ALL, ALL)}
        return {(company, ALL) for company in self.company_ids}


@dataclass(frozen=True)
class Checklists:
    """Checklist selection of one permission set. All parts empty means every checklist."""

    ids: frozenset[str] = frozenset()
    departments: frozenset[str] = frozenset()
    tags: frozenset[str] = frozenset()

    @property
    def unlimited(self) -> bool:
        return not (self.ids or self.departments or self.tags)

    def within(self, capsule: Capsule) -> bool:
        own = Checklists(capsule.checklist_ids, capsule.department_ids, capsule.checklist_tag_ids)
        if own.unlimited:
            return True
        if self.unlimited:
            return False
        return self.ids <= own.ids and self.departments <= own.departments and self.tags <= own.tags


@dataclass(frozen=True)
class Requested:
    tier: str
    grants: Mapping[str, Iterable[str]]
    scope: Scope = field(default_factory=Scope)
    checklists: Checklists = field(default_factory=Checklists)


@dataclass(frozen=True)
class Violation:
    """`feature` is "licence" for a tier above the caller's licence (then `action` is the tier)."""

    feature: str
    action: str
    company_id: str | None
    location_id: str | None
    reason: str


def _covers(capsule: Capsule, company: str, location: str) -> bool:
    if company == ALL:
        return not capsule.entity_ids and not capsule.location_ids
    if location == ALL:
        company_ok = not capsule.entity_ids or company in capsule.entity_ids
        return company_ok and not capsule.location_ids
    return capsule.covers_location(company, location)


def _units(r: Requested, company_of: Mapping[str, str]) -> set[tuple[str, str, str, str]]:
    places = r.scope.units(company_of)
    return {
        (feature, action, company, location)
        for feature, actions in r.grants.items()
        for action in actions
        for company, location in places
    }


def check_grant(
    caller: Caller,
    requested: Requested,
    *,
    company_of: Mapping[str, str],
    existing: Requested | None = None,
) -> list[Violation]:
    """Violations, sorted; empty when the caller may save `requested`.

    `company_of` maps each active location id of the tenant to its company id.
    """
    if caller.is_owner:
        return []
    out: list[Violation] = []
    if TIER_RANK[requested.tier] > TIER_RANK[caller.licence_type]:
        out.append(Violation("licence", requested.tier, None, None, "above_your_licence"))
    kept = _units(existing, company_of) if existing is not None else set()
    capsules = caller.entitlement.capsules
    for feature, action, company, location in sorted(_units(requested, company_of) - kept):
        if not any(
            c.grants_action(feature, action) and _covers(c, company, location) for c in capsules
        ):
            out.append(Violation(feature, action, company, location, "above_your_access"))
    out.extend(_checklist_violations(capsules, requested, existing))
    return out


def _checklist_violations(
    capsules: Iterable[Capsule], requested: Requested, existing: Requested | None
) -> list[Violation]:
    out: list[Violation] = []
    for feature in sorted(set(requested.grants) & CHECKLIST_FEATURES):
        kept = (
            set(existing.grants.get(feature, ()))
            if existing is not None and existing.checklists == requested.checklists
            else set()
        )
        for action in sorted(set(requested.grants[feature]) - kept):
            if not any(
                c.grants_action(feature, action) and requested.checklists.within(c)
                for c in capsules
            ):
                out.append(Violation(feature, action, None, None, "above_your_checklists"))
    return out


def check_role(
    caller: Caller, sets: Iterable[Requested], *, company_of: Mapping[str, str]
) -> list[Violation]:
    """Assigning a role (or a user's role and licence) needs every one of its sets to pass."""
    out: list[Violation] = []
    for one in sets:
        out.extend(v for v in check_grant(caller, one, company_of=company_of) if v not in out)
    return out
