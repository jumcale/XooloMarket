"""Somaliland regions and districts used for validation and the cascading picker.

Keys are stable slugs; display names (Somali/English) live in the frontend dictionaries.
The district list is a starting point: please have someone local review it (PLAN.md).
"""

from app.models.enums import Region

DISTRICTS: dict[Region, tuple[str, ...]] = {
    Region.awdal: ("borama", "baki", "lughaya", "zeila"),
    Region.maroodi_jeex: ("hargeisa", "gabiley", "baligubadle", "salahlay"),
    Region.saaxil: ("berbera", "sheikh"),
    Region.togdheer: ("burao", "oodweyne", "buhoodle"),
    Region.sanaag: ("erigavo", "el_afweyn", "badhan", "laasqoray", "dhahar"),
    Region.sool: ("las_anod", "hudun", "taleh", "ainabo"),
}


def is_valid_district(region: Region | str, district: str) -> bool:
    try:
        return district in DISTRICTS[Region(region)]
    except ValueError:
        return False
