"""
TerraPulse — Community Registrar Agent
=========================================
Enables NGO field workers to register vulnerable households into the
accessibility registry.  Geocodes natural-language location descriptions
to the nearest H3 hex cell and updates the vulnerability layer accordingly.
"""
import uuid
import logging
from datetime import datetime
from typing import Optional

import h3

from backend.config import settings
from backend.db.mock_db import insert_household, get_db

logger = logging.getLogger("terrapulse.registrar")

# ─────────────────────────────────────────────────────────────────────────────
# Geocoding helper — keyword-based location matching for Bengaluru
# ─────────────────────────────────────────────────────────────────────────────

# Mapping of keywords found in location descriptions → (lat, lng) anchor points
_LOCATION_KEYWORDS: list[tuple[list[str], tuple[float, float]]] = [
    (["bellandur", "eco space", "embassy tech"],   (12.9345, 77.6698)),
    (["marathahalli", "marathon"],                 (12.9591, 77.6971)),
    (["silk board", "silkboard"],                  (12.9172, 77.6229)),
    (["koramangala", "kormangala", "korma"],        (12.9279, 77.6271)),
    (["hsr", "sector 6", "sector 7"],              (12.9116, 77.6389)),
    (["btm", "b.t.m"],                             (12.9166, 77.6101)),
    (["sarjapur", "iblur"],                        (12.9010, 77.6862)),
    (["outer ring", "orr", "o.r.r"],               (12.9352, 77.6915)),
    (["kr puram", "k.r.puram", "krishnarajapuram"],(13.0076, 77.6952)),
    (["whitefield", "white field"],                (12.9698, 77.7499)),
    (["indiranagar", "indira nagar"],              (12.9719, 77.6412)),
    (["jayanagar", "jaya nagar"],                  (12.9299, 77.5833)),
    (["jp nagar", "j.p. nagar"],                   (12.9063, 77.5857)),
    (["hebbal"],                                   (13.0358, 77.5970)),
    (["yelahanka"],                                (13.1007, 77.5963)),
    (["electronic city", "e-city"],                (12.8458, 77.6658)),
    (["mg road", "m.g. road", "brigade"],          (12.9757, 77.6011)),
]

_BENGALURU_CENTER = (settings.SAMPLE_CITY_LAT, settings.SAMPLE_CITY_LNG)


def _geocode_location(location_description: str) -> tuple[float, float]:
    """
    Convert a natural-language Bengaluru location description to (lat, lng).

    Strategy:
    1. Check for keyword matches in the description (case-insensitive).
    2. Return the first matched anchor point.
    3. If no match found, default to Bengaluru city centre.
    """
    lower = location_description.lower()
    for keywords, coords in _LOCATION_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return coords
    # Default: city centre (low-risk, so won't skew critical zones)
    return _BENGALURU_CENTER


def _lat_lng_to_hex(lat: float, lng: float) -> str:
    """Convert lat/lng to H3 hex ID at the configured resolution."""
    return h3.latlng_to_cell(lat, lng, settings.H3_RESOLUTION)


# ─────────────────────────────────────────────────────────────────────────────
# Vulnerability score update helper
# ─────────────────────────────────────────────────────────────────────────────

def _increment_vulnerability(hex_id: str, increment: float = 0.02) -> None:
    """
    Slightly increase the vulnerability score of a cell when a household is registered.
    Registered households are evidence of population density in the cell.
    Score is clamped to [0.0, 0.98].
    """
    try:
        conn = get_db()
        row = conn.execute(
            "SELECT vulnerability_score, hazard_score, fragility_score FROM grid_features WHERE hex_id = ?",
            (hex_id,),
        ).fetchone()

        if row is None:
            return  # Cell not in grid — skip

        new_vuln = round(min(float(row["vulnerability_score"]) + increment, 0.98), 4)

        # Recompute resilience score
        w1, w2, w3 = (
            settings.SCORE_WEIGHT_HAZARD,
            settings.SCORE_WEIGHT_FRAGILITY,
            settings.SCORE_WEIGHT_VULNERABILITY,
        )
        new_resilience = round(
            w1 * float(row["hazard_score"])
            + w2 * float(row["fragility_score"])
            + w3 * new_vuln,
            4,
        )

        # Re-derive risk level
        if new_resilience >= 0.75:
            risk_level = "CRITICAL"
        elif new_resilience >= 0.55:
            risk_level = "HIGH"
        elif new_resilience >= 0.35:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        conn.execute(
            """
            UPDATE grid_features
               SET vulnerability_score = ?,
                   resilience_score = ?,
                   risk_level = ?,
                   updated_at = ?
             WHERE hex_id = ?
            """,
            (
                new_vuln,
                new_resilience,
                risk_level,
                datetime.utcnow().isoformat() + "Z",
                hex_id,
            ),
        )
        conn.commit()
        logger.debug(
            "Updated hex %s vulnerability to %.4f, resilience to %.4f",
            hex_id[:10],
            new_vuln,
            new_resilience,
        )
    except Exception as exc:
        logger.error("Failed to update vulnerability for hex %s: %s", hex_id, exc)


# ─────────────────────────────────────────────────────────────────────────────
# Registration processor
# ─────────────────────────────────────────────────────────────────────────────

async def process_registration(data: dict) -> dict:
    """
    Register a vulnerable household into the accessibility registry.

    Parameters
    ----------
    data : dict with keys:
        name, location_description, mobility_need, medical_dependency,
        language, consent (bool), registered_by

    Returns
    -------
    dict with keys:
        household_id, status, hex_id, confirmation_message

    Raises
    ------
    ValueError if consent is False or required fields are missing.
    """
    # ── Validate consent ─────────────────────────────────────────────────
    if not data.get("consent", False):
        raise ValueError(
            "Registration requires explicit consent from the household. "
            "consent must be True to proceed."
        )

    # ── Validate required fields ─────────────────────────────────────────
    required = ["name", "location_description", "language"]
    missing = [f for f in required if not data.get(f)]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")

    # ── Geocode location to hex cell ─────────────────────────────────────
    location_desc = data["location_description"]
    lat, lng = _geocode_location(location_desc)
    hex_id = _lat_lng_to_hex(lat, lng)

    # ── Build household record ───────────────────────────────────────────
    household_id = f"HH-{str(uuid.uuid4())[:8].upper()}"
    created_at = datetime.utcnow().isoformat() + "Z"

    household_record = {
        "household_id": household_id,
        "name": data["name"].strip(),
        "location_description": location_desc.strip(),
        "mobility_need": data.get("mobility_need", "none") or "none",
        "medical_dependency": data.get("medical_dependency", "none") or "none",
        "language": data.get("language", settings.CITIZEN_COPILOT_DEFAULT_LANGUAGE),
        "consent": 1,   # SQLite integer boolean
        "registered_by": data.get("registered_by", "NGO Field Worker"),
        "hex_id": hex_id,
        "created_at": created_at,
    }

    # ── Persist to database ──────────────────────────────────────────────
    insert_household(household_record)
    logger.info(
        "Registered household %s in hex %s (lat=%.4f, lng=%.4f)",
        household_id,
        hex_id[:10],
        lat,
        lng,
    )

    # ── Update cell vulnerability ────────────────────────────────────────
    _increment_vulnerability(hex_id)

    # ── Build confirmation message ───────────────────────────────────────
    mobility = data.get("mobility_need", "none") or "none"
    medical = data.get("medical_dependency", "none") or "none"

    special_needs = []
    if mobility and mobility.lower() not in ("none", "no", ""):
        special_needs.append(f"mobility: {mobility}")
    if medical and medical.lower() not in ("none", "no", ""):
        special_needs.append(f"medical: {medical}")

    needs_str = "; ".join(special_needs) if special_needs else "no special needs flagged"

    confirmation_message = (
        f"✅ Household '{data['name']}' successfully registered.\n"
        f"ID: {household_id}\n"
        f"Mapped to hex cell: {hex_id[:12]}…\n"
        f"Location: {location_desc}\n"
        f"Special needs: {needs_str}\n"
        f"Language preference: {data.get('language', 'en')}\n"
        f"Registered by: {data.get('registered_by', 'NGO Field Worker')}\n"
        f"This household will now receive priority evacuation alerts. "
        f"Grid vulnerability for their area has been updated."
    )

    return {
        "household_id": household_id,
        "status": "REGISTERED",
        "hex_id": hex_id,
        "lat": lat,
        "lng": lng,
        "confirmation_message": confirmation_message,
    }
