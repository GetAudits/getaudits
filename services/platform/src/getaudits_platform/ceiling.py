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
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from getaudits_shared.entitlement import Capsule, Entitlement

from getaudits_platform.entitlements import TIER_RANK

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
class Requested:
    tier: str
    grants: Mapping[str, Iterable[str]]
    scope: Scope = field(default_factory=Scope)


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
    return out


def check_role(
    caller: Caller, sets: Iterable[Requested], *, company_of: Mapping[str, str]
) -> list[Violation]:
    """Assigning a role (or a user's role and licence) needs every one of its sets to pass."""
    out: list[Violation] = []
    for one in sets:
        out.extend(v for v in check_grant(caller, one, company_of=company_of) if v not in out)
    return out
