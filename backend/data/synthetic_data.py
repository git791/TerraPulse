"""
TerraPulse — Synthetic data generation for the Bengaluru monsoon flood scenario.

All functions are deterministic given the same input (seeded numpy RNG)
so the demo always shows the same data on restart.
"""
import json
import math
import numpy as np

# Seed for reproducibility across restarts
_RNG = np.random.default_rng(seed=42)

# ─────────────────────────────────────────────────────────────────────────────
# Flood-zone reference points  (lat, lng)
# ─────────────────────────────────────────────────────────────────────────────
_FLOOD_EPICENTRES = [
    (12.9345, 77.6698),   # Bellandur lake
    (12.9591, 77.6971),   # Marathahalli
    (12.9172, 77.6229),   # Silk Board
    (12.9352, 77.6915),   # ORR near Marathahalli
    (13.0076, 77.6952),   # KR Puram
]

_ELEVATED_SAFE_ZONES = [
    (12.9757, 77.6011),   # MG Road
    (12.9719, 77.6412),   # Indiranagar (elevated)
    (13.0358, 77.5970),   # Hebbal (hillier terrain)
    (13.1007, 77.5963),   # Yelahanka
]

_FRAGILE_EPICENTRES = [
    (12.9166, 77.6101),   # BTM Layout
    (12.9279, 77.6271),   # Koramangala narrow lanes
    (12.9063, 77.5857),   # JP Nagar
    (12.9299, 77.5833),   # Jayanagar
]

_DENSE_POPULATION_ZONES = [
    (12.9345, 77.6698),   # Bellandur (informal settlements near lake)
    (12.9279, 77.6271),   # Koramangala
    (12.9166, 77.6101),   # BTM Layout
    (12.9172, 77.6229),   # Silk Board corridor
]


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two lat/lng points in kilometres."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def _min_distance_to_points(lat: float, lng: float, points: list[tuple]) -> float:
    """Minimum haversine distance (km) from (lat, lng) to any point in the list."""
    return min(_haversine_km(lat, lng, p[0], p[1]) for p in points)


def _proximity_score(
    lat: float,
    lng: float,
    epicentres: list[tuple],
    high_range_km: float = 0.8,
    low_range_km: float = 4.0,
    high_value: float = 0.90,
    low_value: float = 0.10,
) -> float:
    """
    Return a score [0, 1] based on proximity to epicentres.
    Close cells → high_value; far cells → low_value; linear interpolation.
    """
    dist = _min_distance_to_points(lat, lng, epicentres)
    if dist <= high_range_km:
        return high_value
    if dist >= low_range_km:
        return low_value
    # Linear interpolation
    t = (dist - high_range_km) / (low_range_km - high_range_km)
    return high_value + t * (low_value - high_value)


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def generate_hazard_scores(hex_cells: list[dict]) -> dict[str, float]:
    """
    Simulate a monsoon flood event for Bengaluru.

    • Cells near Bellandur / ORR / Marathahalli → hazard 0.70–0.95
    • Cells on elevated ground (MG Road, Indiranagar, Yelahanka) → 0.05–0.30
    • Intermediate areas → gradient based on proximity
    • ±5 % random noise layered on top
    """
    scores: dict[str, float] = {}
    noise = _RNG.uniform(-0.05, 0.05, size=len(hex_cells))

    for i, cell in enumerate(hex_cells):
        lat, lng = cell["lat"], cell["lng"]

        # Base flood proximity score
        flood_score = _proximity_score(
            lat, lng,
            epicentres=_FLOOD_EPICENTRES,
            high_range_km=0.8,
            low_range_km=5.0,
            high_value=0.88,
            low_value=0.12,
        )

        # Boost if far from safe elevated zones
        elev_dist = _min_distance_to_points(lat, lng, _ELEVATED_SAFE_ZONES)
        elevation_penalty = max(0.0, 0.08 * (1.0 - min(elev_dist / 4.0, 1.0)))

        raw = flood_score + elevation_penalty + noise[i]
        scores[cell["hex_id"]] = round(float(np.clip(raw, 0.03, 0.98)), 4)

    return scores


def generate_fragility_scores(hex_cells: list[dict]) -> dict[str, float]:
    """
    Structural fragility of built environment.

    • Older areas (BTM, Koramangala narrow lanes, JP Nagar) → 0.60–0.85
    • Newer planned zones (Whitefield, Electronic City) → 0.20–0.45
    • Gradient in between
    """
    scores: dict[str, float] = {}
    noise = _RNG.uniform(-0.04, 0.04, size=len(hex_cells))

    _MODERN_ZONES = [
        (12.9698, 77.7499),   # Whitefield
        (12.8458, 77.6658),   # Electronic City
        (12.9716, 77.5946),   # CBD / MG Road
        (13.1007, 77.5963),   # Yelahanka — newer layouts
    ]

    for i, cell in enumerate(hex_cells):
        lat, lng = cell["lat"], cell["lng"]

        fragile_score = _proximity_score(
            lat, lng,
            epicentres=_FRAGILE_EPICENTRES,
            high_range_km=0.6,
            low_range_km=4.0,
            high_value=0.82,
            low_value=0.22,
        )

        # Discount fragility for modern planned zones
        modern_dist = _min_distance_to_points(lat, lng, _MODERN_ZONES)
        modernity_discount = max(0.0, 0.10 * (1.0 - min(modern_dist / 3.0, 1.0)))
        raw = fragile_score - modernity_discount + noise[i]
        scores[cell["hex_id"]] = round(float(np.clip(raw, 0.05, 0.92)), 4)

    return scores


def generate_vulnerability_scores(
    hex_cells: list[dict], num_households: int = 0
) -> dict[str, float]:
    """
    Social vulnerability based on population density proxy and household data.

    • Dense informal areas near flood zones → 0.65–0.90
    • Lower density / commercial areas → 0.15–0.50
    • Registered households boost vulnerability slightly (more people at risk)
    """
    scores: dict[str, float] = {}
    noise = _RNG.uniform(-0.04, 0.06, size=len(hex_cells))

    # Household density boost — each registered household adds a tiny fraction
    hh_boost = min(num_households * 0.001, 0.08)

    for i, cell in enumerate(hex_cells):
        lat, lng = cell["lat"], cell["lng"]

        density_score = _proximity_score(
            lat, lng,
            epicentres=_DENSE_POPULATION_ZONES,
            high_range_km=0.7,
            low_range_km=4.5,
            high_value=0.85,
            low_value=0.18,
        )

        raw = density_score + hh_boost + noise[i]
        scores[cell["hex_id"]] = round(float(np.clip(raw, 0.05, 0.95)), 4)

    return scores


def generate_active_alerts(hazard_score: float) -> str:
    """
    Return a JSON-serialised list of active alert types based on hazard level.

    hazard >= 0.80 → Critical alerts
    hazard >= 0.60 → High alerts
    hazard >= 0.40 → Medium alerts
    hazard < 0.40  → Monitoring only
    """
    if hazard_score >= 0.80:
        alerts = ["Flood Warning", "Road Closure", "Evacuation Advisory", "Power Outage Risk"]
    elif hazard_score >= 0.60:
        alerts = ["Flood Watch", "Road Waterlogging", "Low-lying Area Alert"]
    elif hazard_score >= 0.40:
        alerts = ["Heavy Rain Advisory", "Storm Drain Overflow Watch"]
    else:
        alerts = ["Monitoring Active"]

    return json.dumps(alerts)


def generate_citizen_reports() -> list[dict]:
    """
    Return 12 synthetic citizen reports that simulate real WhatsApp/SMS
    messages received by the TerraPulse platform during the monsoon flood.
    """
    reports = [
        {
            "id": "rpt_001",
            "text": "Water level near Bellandur lake has risen by 2 feet in the last hour! Many cars submerged on ORR service road.",
            "channel": "WhatsApp",
            "location_description": "Bellandur, near Eco Space Tech Park",
            "sentiment": "urgent",
            "timestamp": "2026-07-03T06:15:00Z",
        },
        {
            "id": "rpt_002",
            "text": "Silk Board flyover approach completely waterlogged. Traffic standstill. Buses unable to move.",
            "channel": "WhatsApp",
            "location_description": "Silk Board junction",
            "sentiment": "urgent",
            "timestamp": "2026-07-03T06:22:00Z",
        },
        {
            "id": "rpt_003",
            "text": "Our ground floor is flooded. We have 3 elderly members who cannot walk. Please send help to BTM 2nd stage.",
            "channel": "SMS",
            "location_description": "BTM Layout 2nd Stage, near water tank",
            "sentiment": "distressed",
            "timestamp": "2026-07-03T06:30:00Z",
        },
        {
            "id": "rpt_004",
            "text": "Koramangala 5th block road completely blocked by water. 80th feet road also flooded.",
            "channel": "WhatsApp",
            "location_description": "Koramangala 5th Block",
            "sentiment": "concerned",
            "timestamp": "2026-07-03T06:35:00Z",
        },
        {
            "id": "rpt_005",
            "text": "ನಮ್ಮ ಮನೆಯ ಮೊದಲ ಮಹಡಿಗೆ ನೀರು ಬಂದಿದೆ. HSR layout 7th sector. ದಯಮಾಡಿ ಸಹಾಯ ಮಾಡಿ.",
            "channel": "WhatsApp",
            "location_description": "HSR Layout 7th Sector",
            "sentiment": "distressed",
            "timestamp": "2026-07-03T06:40:00Z",
        },
        {
            "id": "rpt_006",
            "text": "Marathahalli bridge is inaccessible. Emergency vehicles are unable to cross.",
            "channel": "SMS",
            "location_description": "Marathahalli Bridge",
            "sentiment": "urgent",
            "timestamp": "2026-07-03T06:48:00Z",
        },
        {
            "id": "rpt_007",
            "text": "Relief camp at BBMP Koramangala hall is full. Please open another shelter.",
            "channel": "WhatsApp",
            "location_description": "BBMP Community Hall, Koramangala",
            "sentiment": "concerned",
            "timestamp": "2026-07-03T07:00:00Z",
        },
        {
            "id": "rpt_008",
            "text": "Power lines down near HSR Layout 6th Sector. Dangerous situation with standing water.",
            "channel": "WhatsApp",
            "location_description": "HSR Layout 6th Sector",
            "sentiment": "urgent",
            "timestamp": "2026-07-03T07:05:00Z",
        },
        {
            "id": "rpt_009",
            "text": "Child missing near Agara lake. Heavy current. Need immediate rescue team.",
            "channel": "SMS",
            "location_description": "Agara Lake, HSR Layout",
            "sentiment": "distressed",
            "timestamp": "2026-07-03T07:10:00Z",
        },
        {
            "id": "rpt_010",
            "text": "Diesel generator shortage at Sarjapur Road shelter. 200+ people without lights.",
            "channel": "WhatsApp",
            "location_description": "Sarjapur Road, Iblur village",
            "sentiment": "concerned",
            "timestamp": "2026-07-03T07:15:00Z",
        },
        {
            "id": "rpt_011",
            "text": "Water started entering Electronic City Phase 1. Companies evacuating staff.",
            "channel": "WhatsApp",
            "location_description": "Electronic City Phase 1",
            "sentiment": "concerned",
            "timestamp": "2026-07-03T07:20:00Z",
        },
        {
            "id": "rpt_012",
            "text": "KR Puram bridge submerged. Please divert traffic via Tin Factory.",
            "channel": "SMS",
            "location_description": "KR Puram Bridge",
            "sentiment": "urgent",
            "timestamp": "2026-07-03T07:25:00Z",
        },
    ]
    return reports
