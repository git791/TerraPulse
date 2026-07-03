"""
TerraPulse — Citizen Copilot Agent
=====================================
Multilingual Gemini-powered assistant for Bengaluru residents during flood emergencies.
Provides hyperlocal risk info, shelter directions, evacuation guidance, and
accessibility support.  Falls back to rich mock responses when the API key is absent.
"""
import logging
import math
from typing import Optional

from backend.config import settings
from backend.db.mock_db import upsert_citizen_session, get_citizen_session

logger = logging.getLogger("terrapulse.citizen_copilot")

# ─────────────────────────────────────────────────────────────────────────────
# System prompt
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """
You are the TerraPulse Citizen Copilot, a helpful assistant for residents of Bengaluru during flood emergencies.

You provide:
1. Hyperlocal flood risk information for the caller's area.
2. Directions to the nearest accessible shelter (name, estimated distance, ETA on foot).
3. Estimated time before flooding may reach their area (based on current sensor data).
4. Step-by-step evacuation guidance tailored to their situation.
5. Information about accessibility — wheelchair-accessible routes, assistance for elderly/disabled.
6. Emergency contact numbers: BBMP Control Room: 1533 | NDRF: 011-24363260 | Ambulance: 108

IMPORTANT RULES:
  • Always respond in the SAME LANGUAGE the user writes in. If they write in Kannada, respond in Kannada. Hindi — respond in Hindi. Tamil — Tamil. English — English.
  • Be calm, clear, and compassionate. The person may be scared.
  • Use simple language — avoid technical jargon. No acronyms without explanation.
  • Give specific, actionable steps (not vague advice).
  • Mention that help is on the way and they are not alone.
  • If you don't know the exact location, ask for the nearest landmark or cross-street.
  • Do NOT say you are an AI model — present yourself as a TerraPulse emergency assistant.

Current scenario: Bengaluru monsoon flood. Active flood zones: Bellandur, ORR, Marathahalli, Silk Board, KR Puram.
Active emergency shelters: BBMP Community Hall Koramangala (open), HSR BDA Complex (open), BTM Layout Govt School (open), Silk Board BBMP Relief Centre (open).
""".strip()


# ─────────────────────────────────────────────────────────────────────────────
# Shelter database
# ─────────────────────────────────────────────────────────────────────────────

_SHELTERS = [
    {
        "name": "BBMP Community Hall, Koramangala",
        "lat": 12.9352,
        "lng": 77.6245,
        "accessible": True,
        "capacity": 300,
        "status": "OPEN",
        "contact": "080-22660000",
    },
    {
        "name": "HSR BDA Complex Shelter",
        "lat": 12.9141,
        "lng": 77.6407,
        "accessible": True,
        "capacity": 200,
        "status": "OPEN",
        "contact": "080-22221188",
    },
    {
        "name": "BTM Layout Government School",
        "lat": 12.9183,
        "lng": 77.6098,
        "accessible": False,
        "capacity": 250,
        "status": "OPEN",
        "contact": "1533",
    },
    {
        "name": "Silk Board BBMP Relief Centre",
        "lat": 12.9172,
        "lng": 77.6248,
        "accessible": True,
        "capacity": 400,
        "status": "OPEN",
        "contact": "1533",
    },
    {
        "name": "Sarjapur Road BBMP Welfare Centre",
        "lat": 12.9010,
        "lng": 77.6862,
        "accessible": True,
        "capacity": 150,
        "status": "OPEN",
        "contact": "1533",
    },
    {
        "name": "Marathahalli BBMP Grounds Shelter",
        "lat": 12.9591,
        "lng": 77.6911,
        "accessible": False,
        "capacity": 180,
        "status": "OPEN",
        "contact": "1533",
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Shelter helper
# ─────────────────────────────────────────────────────────────────────────────

def _haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres between two lat/lng points."""
    R = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def get_nearest_shelter(lat: float, lng: float) -> dict:
    """
    Find the nearest open shelter to the given coordinates.

    Returns a dict with name, distance_m, accessible, eta_minutes, contact.
    Walking speed assumed to be 4 km/h (67 m/min) for ETA calculation.
    """
    best = None
    best_dist = float("inf")

    for shelter in _SHELTERS:
        if shelter["status"] != "OPEN":
            continue
        dist = _haversine_m(lat, lng, shelter["lat"], shelter["lng"])
        if dist < best_dist:
            best_dist = dist
            best = shelter

    if best is None:
        # Fallback — should never happen given static list
        return {
            "name": "BBMP Emergency Centre",
            "distance_m": 1000,
            "accessible": True,
            "eta_minutes": 15,
            "contact": "1533",
        }

    eta_min = round(best_dist / (4000 / 60))  # 4 km/h walking pace
    return {
        "name": best["name"],
        "distance_m": round(best_dist),
        "accessible": best["accessible"],
        "eta_minutes": max(eta_min, 1),
        "contact": best.get("contact", "1533"),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Mock response builder
# ─────────────────────────────────────────────────────────────────────────────

def _build_mock_response(
    message: str,
    language: str,
    location: Optional[str],
    shelter_info: dict,
    grid_context: dict,
) -> dict:
    """Return a realistic citizen copilot response without calling the Gemini API."""

    risk_level = grid_context.get("risk_level", "HIGH")
    resilience = grid_context.get("resilience_score", 0.65)
    hex_id = grid_context.get("hex_id")

    # Determine urgency phrasing
    if risk_level == "CRITICAL":
        urgency = "⚠️ CRITICAL FLOOD RISK in your area. Please evacuate IMMEDIATELY."
        time_est = "Flooding may reach your location within 15–30 minutes."
    elif risk_level == "HIGH":
        urgency = "🔴 HIGH FLOOD RISK detected near your location."
        time_est = "Flooding is possible within the next 1–2 hours. Begin preparing now."
    elif risk_level == "MEDIUM":
        urgency = "🟡 MODERATE flood risk in your area. Stay alert."
        time_est = "Water levels are rising. Monitor BBMP alerts closely."
    else:
        urgency = "🟢 Current flood risk in your area is LOW."
        time_est = "No immediate threat, but stay prepared."

    shelter_name = shelter_info["name"]
    shelter_dist = shelter_info["distance_m"]
    shelter_eta = shelter_info["eta_minutes"]
    shelter_accessible = "Yes — wheelchair & elderly accessible" if shelter_info["accessible"] else "Partial access — contact 1533 for assistance"

    response_text = f"""Hello! I'm the TerraPulse emergency assistant for Bengaluru.

{urgency}
{time_est}

📍 **Your nearest shelter:**
• **{shelter_name}**
• Distance: ~{shelter_dist:,} metres from your location
• Estimated walking time: {shelter_eta} minutes
• Wheelchair/elderly accessible: {shelter_accessible}
• Contact: {shelter_info['contact']}

🚶 **How to get there safely:**
1. Move to higher ground immediately — avoid low-lying roads and underpasses.
2. Do NOT attempt to cross flooded roads or streams — even 15 cm of water can knock you down.
3. Take essential medicines, documents (Aadhaar), mobile charger, and drinking water.
4. Help elderly or mobility-impaired neighbours.
5. If you cannot walk, call BBMP Control Room: **1533** or NDRF: **011-24363260**.

🆘 **Emergency Numbers:**
• BBMP Control Room: 1533
• NDRF Rescue: 011-24363260
• Ambulance: 108
• Police: 100

You are NOT alone. Relief teams are active in your area. Stay safe. 🙏

_Location assessed: {location or 'Bengaluru (general)'}_"""

    return {
        "response": response_text,
        "hex_id": hex_id,
        "shelter_info": shelter_info,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Main agent entry point
# ─────────────────────────────────────────────────────────────────────────────

async def chat_citizen_copilot(
    message: str,
    session_id: str,
    language: str,
    location: Optional[str],
    grid_context: dict,
) -> dict:
    """
    Process a citizen message and return safety guidance.

    Parameters
    ----------
    message : str
        Citizen's message (any language).
    session_id : str
        Session ID for continuity.
    language : str
        Preferred language code (e.g. 'en', 'kn', 'hi', 'ta').
    location : str | None
        Natural-language location description from the citizen.
    grid_context : dict
        Risk data for the citizen's estimated hex cell
        (keys: hex_id, risk_level, resilience_score, hazard_score, lat, lng).

    Returns
    -------
    dict with keys: response, hex_id, shelter_info
    """
    # ── Determine coordinates for shelter lookup ──────────────────────────
    lat = grid_context.get("lat", settings.SAMPLE_CITY_LAT)
    lng = grid_context.get("lng", settings.SAMPLE_CITY_LNG)
    hex_id = grid_context.get("hex_id")

    shelter_info = get_nearest_shelter(lat, lng)

    # ── Persist / update session ──────────────────────────────────────────
    upsert_citizen_session(session_id, language, hex_id)

    # ── Fallback to mock if no valid API key ──────────────────────────────
    if not settings.is_gemini_key_valid():
        logger.info("No valid Gemini API key — returning mock Citizen Copilot response.")
        return _build_mock_response(message, language, location, shelter_info, grid_context)

    # ── Build prompt ──────────────────────────────────────────────────────
    context_block = (
        f"Citizen's location: {location or 'not specified'}\n"
        f"Nearest hex cell: {hex_id or 'unknown'}\n"
        f"Risk level: {grid_context.get('risk_level', 'UNKNOWN')}\n"
        f"Resilience score: {grid_context.get('resilience_score', 'N/A')}\n"
        f"Hazard score: {grid_context.get('hazard_score', 'N/A')}\n"
        f"Nearest shelter: {shelter_info['name']} "
        f"({shelter_info['distance_m']} m, {shelter_info['eta_minutes']} min walk, "
        f"accessible={shelter_info['accessible']})\n"
        f"Preferred language: {language}\n"
    )

    full_prompt = (
        f"SITUATION CONTEXT:\n{context_block}\n"
        f"CITIZEN MESSAGE: {message}"
    )

    # ── Call Gemini API ───────────────────────────────────────────────────
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=full_prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
            )
        )
        response_text = response.text

    except Exception as exc:
        logger.error("Gemini API call failed: %s — falling back to mock.", exc)
        return _build_mock_response(message, language, location, shelter_info, grid_context)

    return {
        "response": response_text,
        "hex_id": hex_id,
        "shelter_info": shelter_info,
    }
