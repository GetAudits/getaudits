"""Entitlement rules (plan "Entitlement rules (union)").

Each policy capsule is judged on its own. A user's entitlement is the union over the capsules of
all their roles' policies. Empty `entity_ids`, `location_ids` and `department_ids` mean "no
restriction on that dimension" (plan A6, decided). The licence tier is a ceiling: a capsule only
counts when the user's licence type is in the capsule's tier set (an empty set counts for nobody).
Department, checklist, tag and hierarchy scopes are stored and returned here but enforced by the
modules that own that data.
"""

from collections.abc import Iterable, Mapping

from pydantic import BaseModel, ConfigDict, Field


class Capsule(BaseModel):
    model_config = ConfigDict(frozen=True)

    policy_id: str = ""
    policy_name: str = ""
    entity_ids: frozenset[str] = frozenset()
    department_ids: frozenset[str] = frozenset()
    location_ids: frozenset[str] = frozenset()
    checklist_ids: frozenset[str] = frozenset()
    checklist_tag_ids: frozenset[str] = frozenset()
    licence_types: frozenset[str] = frozenset()
    grants: Mapping[str, frozenset[str]] = Field(default_factory=dict)  # feature -> actions

    def covers_company(self, company_id: str, company_location_ids: Iterable[str]) -> bool:
        if not self.entity_ids and not self.location_ids:
            return True
        if company_id in self.entity_ids:
            return True
        return any(loc in self.location_ids for loc in company_location_ids)

    def covers_location(self, company_id: str, location_id: str) -> bool:
        entity_ok = not self.entity_ids or company_id in self.entity_ids
        location_ok = not self.location_ids or location_id in self.location_ids
        return entity_ok and location_ok

    def covers_department(self, department_id: str) -> bool:
        return not self.department_ids or department_id in self.department_ids

    def grants_action(self, feature: str, action: str) -> bool:
        return action in self.grants.get(feature, frozenset())


class Entitlement(BaseModel):
    model_config = ConfigDict(frozen=True)

    licence_type: str
    capsules: tuple[Capsule, ...]

    @classmethod
    def from_capsules(cls, capsules: Iterable[Capsule], *, licence_type: str) -> "Entitlement":
        """Keep only the capsules the user's licence tier allows."""
        usable = tuple(c for c in capsules if licence_type in c.licence_types)
        return cls(licence_type=licence_type, capsules=usable)


def allows_company(
    ent: Entitlement, company_id: str, company_location_ids: Iterable[str] = ()
) -> bool:
    locations = tuple(company_location_ids)
    return any(c.covers_company(company_id, locations) for c in ent.capsules)


def allows_location(ent: Entitlement, company_id: str, location_id: str) -> bool:
    return any(c.covers_location(company_id, location_id) for c in ent.capsules)


def allows_action(
    ent: Entitlement,
    feature: str,
    action: str,
    *,
    company_id: str | None = None,
    location_id: str | None = None,
    department_id: str | None = None,
) -> bool:
    """True when one capsule grants the action and, if a target is given, also covers it.

    With a location target (company_id and location_id) the location rule applies; with only a
    company target the company rule applies, using no location knowledge (pass
    `allows_company` first when company location ids matter). A department target must be in
    the same capsule's departments (feature 002, FR-002-26: each set applies to its own data).
    """
    for capsule in ent.capsules:
        if not capsule.grants_action(feature, action):
            continue
        if department_id is not None and not capsule.covers_department(department_id):
            continue
        if location_id is not None:
            if company_id is None:
                raise ValueError("company_id is required with location_id")
            if not capsule.covers_location(company_id, location_id):
                continue
        elif company_id is not None and not capsule.covers_company(company_id, ()):
            continue
        return True
    return False


def visible_company_ids(ent: Entitlement, all_companies: Mapping[str, Iterable[str]]) -> list[str]:
    """`all_companies` maps company id to the ids of its locations. Order is preserved."""
    return [cid for cid, locs in all_companies.items() if allows_company(ent, cid, locs)]
