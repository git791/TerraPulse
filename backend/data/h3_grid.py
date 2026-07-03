"""
TerraPulse — H3 hex grid generation for Bengaluru.

Generates ~200-300 H3 resolution-9 cells covering the monsoon flood-prone zones:
  • Bellandur lake / storm-drain corridor
  • Outer Ring Road
  • Koramangala, HSR Layout, BTM Layout
  • Marathahalli
  • Central Bengaluru (MG Road, Indiranagar)

H3 resolution 9 → edge length ≈ 174 m, area ≈ 0.1 km².
"""
import h3
from backend.config import settings

# ---------------------------------------------------------------------------
# Key landmark coordinates (lat, lng)
# ---------------------------------------------------------------------------
_LANDMARKS = {
    "center":        (12.9716, 77.5946),   # Bengaluru city centre
    "bellandur":     (12.9345, 77.6698),   # Bellandur lake — highest flood risk
    "koramangala":   (12.9279, 77.6271),   # Dense residential + commercial
    "hsr_layout":    (12.9116, 77.6389),   # HSR Layout
    "btm_layout":    (12.9166, 77.6101),   # BTM Layout
    "marathahalli":  (12.9591, 77.6971),   # Marathahalli bridge flood zone
    "silk_board":    (12.9172, 77.6229),   # Silk Board junction
    "outer_ring_rd": (12.9352, 77.6915),   # ORR near Marathahalli
    "electronic_city": (12.8458, 77.6658), # Electronic City
    "whitefield":    (12.9698, 77.7499),   # Whitefield (eastern zone)
    "indiranagar":   (12.9719, 77.6412),   # Indiranagar
    "jayanagar":     (12.9299, 77.5833),   # Jayanagar
    "mg_road":       (12.9757, 77.6011),   # MG Road
    "jp_nagar":      (12.9063, 77.5857),   # JP Nagar
    "hebbal":        (13.0358, 77.5970),   # Hebbal flyover / lake
    "yelahanka":     (13.1007, 77.5963),   # Yelahanka
    "kr_puram":      (13.0076, 77.6952),   # KR Puram flood zone
    "sarjapur":      (12.9010, 77.6862),   # Sarjapur Road
}

# ---------------------------------------------------------------------------
# Grid generation
# ---------------------------------------------------------------------------

def _cells_around(lat: float, lng: float, k: int) -> set[str]:
    """Return all H3 cells within k rings of the cell containing (lat, lng)."""
    # H3 v4 API: latlng_to_cell + grid_disk  (v3 used geo_to_h3 + k_ring)
    # grid_disk returns a list in v4, so wrap in set() for |= union
    center_cell = h3.latlng_to_cell(lat, lng, settings.H3_RESOLUTION)
    return set(h3.grid_disk(center_cell, k))


def generate_bengaluru_grid() -> list[dict]:
    """
    Generate a realistic H3 grid for Bengaluru covering flood-prone areas.

    Strategy:
      1. For each key landmark, gather a k-ring of cells.
      2. Union all cell sets to remove duplicates.
      3. Return [{hex_id, lat, lng}, ...].

    Total cells: typically 250-350 at resolution 9.
    """
    all_cells: set[str] = set()

    # High-priority flood zones — expand a larger ring
    high_priority = [
        ("bellandur",     3),
        ("marathahalli",  3),
        ("silk_board",    3),
        ("outer_ring_rd", 2),
        ("kr_puram",      2),
        ("sarjapur",      2),
    ]

    # Medium-priority residential areas
    medium_priority = [
        ("koramangala",   2),
        ("hsr_layout",    2),
        ("btm_layout",    2),
        ("indiranagar",   2),
        ("jayanagar",     1),
        ("jp_nagar",      1),
        ("hebbal",        2),
        ("electronic_city", 1),
    ]

    # City fabric / lower risk — 1-ring for context
    context_zones = [
        ("center",      1),
        ("mg_road",     1),
        ("whitefield",  1),
        ("yelahanka",   1),
    ]

    for name, k in high_priority + medium_priority + context_zones:
        lat, lng = _LANDMARKS[name]
        all_cells |= _cells_around(lat, lng, k)

    # Build result list
    result: list[dict] = []
    for hex_id in all_cells:
        # H3 v4: cell_to_latlng returns (lat, lng)
        lat, lng = h3.cell_to_latlng(hex_id)
        result.append({"hex_id": hex_id, "lat": lat, "lng": lng})

    # Sort deterministically so seeding is reproducible
    result.sort(key=lambda c: c["hex_id"])
    return result


def get_flood_zone_cells() -> set[str]:
    """
    Return the set of hex IDs that are considered inside the primary flood zone
    (Bellandur + ORR + Marathahalli corridor).
    Used by scoring functions.
    """
    flood_zone: set[str] = set()
    for name in ("bellandur", "outer_ring_rd", "marathahalli", "silk_board", "kr_puram"):
        lat, lng = _LANDMARKS[name]
        flood_zone |= _cells_around(lat, lng, 2)
    return flood_zone


def get_fragile_area_cells() -> set[str]:
    """
    Return hex IDs for older, denser, less-planned residential areas with
    higher structural fragility (narrow lanes, older buildings).
    """
    fragile: set[str] = set()
    for name in ("btm_layout", "koramangala", "jp_nagar", "jayanagar"):
        lat, lng = _LANDMARKS[name]
        fragile |= _cells_around(lat, lng, 2)
    return fragile
