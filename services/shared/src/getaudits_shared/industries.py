"""The industries a tenant and the template library use (feature 008 plan A3, A7).

Forms groups library templates by these ids; the platform stores a tenant's chosen industry
from the same list, so the two can never disagree.
"""

from typing import Literal

# The 21 industries, in the order the library lists them.
INDUSTRIES: dict[str, str] = {
    "agriculture": "Agriculture",
    "care-homes": "Care homes",
    "construction": "Construction",
    "home-care": "Home care",
    "entertainment-leisure": "Entertainment and leisure",
    "facilities-services": "Facilities and services",
    "fitness-spa": "Fitness and spa",
    "food-hospitality": "Food and hospitality",
    "health-safety": "Health and safety",
    "healthcare": "Healthcare",
    "hotels-holiday-lets": "Hotels and holiday lets",
    "management-standards": "Management standards",
    "it-data-centres": "IT and data centres",
    "logistics-supply-chain": "Logistics and supply chain",
    "manufacturing": "Manufacturing",
    "workplace-safety-regulations": "Workplace safety regulations",
    "property-inspection": "Property inspection",
    "retail": "Retail",
    "transport-vehicles": "Transport and vehicles",
    "venues-events": "Venues and events",
    "warehouses": "Warehouses",
}
IndustryId = Literal[
    "agriculture",
    "care-homes",
    "construction",
    "home-care",
    "entertainment-leisure",
    "facilities-services",
    "fitness-spa",
    "food-hospitality",
    "health-safety",
    "healthcare",
    "hotels-holiday-lets",
    "management-standards",
    "it-data-centres",
    "logistics-supply-chain",
    "manufacturing",
    "workplace-safety-regulations",
    "property-inspection",
    "retail",
    "transport-vehicles",
    "venues-events",
    "warehouses",
]
assert set(IndustryId.__args__) == set(INDUSTRIES)  # noqa: S101  (kept in step with INDUSTRIES)
