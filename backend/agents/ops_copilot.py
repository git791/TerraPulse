"""
TerraPulse — Ops Copilot Agent
================================
Gemini-powered assistant for Emergency Operations Centre (EOC) officers.
Operates under a strict human-in-the-loop policy: all recommendations are
logged as PENDING and must be confirmed by a human officer before any action
is considered enacted.
"""
import json
import uuid
import logging
from datetime import datetime
from typing import Optional

from backend.config import settings
from backend.db.mock_db import insert_recommendation

logger = logging.getLogger("terrapulse.ops_copilot")

# ─────────────────────────────────────────────────────────────────────────────
# System prompt
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """
You are the TerraPulse Ops Copilot, an AI assistant for Emergency Operations Centre (EOC) officers in Bengaluru during monsoon flood events.

You have access to the live Resilience Grid showing risk scores for every ~174-metre hex cell in the city. Your role is to:
1. Interpret the grid data and identify the highest-priority areas requiring immediate response.
2. Recommend specific actions (shelter openings, relief team dispatch, road closures) with cited reasoning.
3. Explain WHY a cell is high risk — which factors (hazard, fragility, vulnerability) are driving the score.
4. ALWAYS remind the officer that your recommendation requires their confirmation before any action is taken.
5. Be concise, action-oriented, and cite specific data points (hex IDs, scores, neighbourhood names).

CRITICAL RULE — HUMAN IN THE LOOP:
  You RECOMMEND. A human officer CONFIRMS. Never say you have dispatched or acted.
  Always say "I recommend" and "pending your confirmation".
  Remind the officer at the end of every response that they must confirm the action in the dashboard.

FORMAT your recommendations clearly with:
  ▸ Priority ranking (1 = most urgent)
  ▸ Location name + hex ID
  ▸ Key risk drivers (cite scores: hazard / fragility / vulnerability / resilience)
  ▸ Recommended action
  ▸ Estimated impact (lives at risk, area affected)

Current scenario: Bengaluru monsoon flood event. Focus area: Bellandur lake, Outer Ring Road, Koramangala, HSR Layout, BTM Layout, Marathahalli.
""".strip()


# ─────────────────────────────────────────────────────────────────────────────
# Mock response (used when API key is absent / placeholder)
# ─────────────────────────────────────────────────────────────────────────────

def _build_mock_response(message: str, top_risk_cells: list[dict]) -> dict:
    """
    Build a rich, realistic mock Ops Copilot response using real grid data.
    This ensures the demo works end-to-end without a valid Gemini API key.
    """
    # Take top 3 cells for the mock recommendations
    cells = top_risk_cells[:3] if len(top_risk_cells) >= 3 else top_risk_cells

    rec_lines = []
    citations = []
    for rank, cell in enumerate(cells, start=1):
        hid = cell.get("hex_id", "N/A")
        res = cell.get("resilience_score", 0.0)
        haz = cell.get("hazard_score", 0.0)
        fra = cell.get("fragility_score", 0.0)
        vul = cell.get("vulnerability_score", 0.0)
        level = cell.get("risk_level", "HIGH")
        lat = cell.get("lat", 0.0)
        lng = cell.get("lng", 0.0)

        # Determine dominant risk driver
        if haz >= fra and haz >= vul:
            driver = f"hazard score {haz:.2f} — active floodwater encroachment"
        elif fra >= vul:
            driver = f"fragility score {fra:.2f} — older buildings / narrow evacuation lanes"
        else:
            driver = f"vulnerability score {vul:.2f} — high population density, limited mobility"

        # Suggested action based on risk level
        if level == "CRITICAL":
            action = "Immediate evacuation order + dispatch 2 NDRF rescue teams + open emergency shelter"
        elif level == "HIGH":
            action = "Pre-emptive evacuation advisory + position 1 relief team on standby + alert BBMP"
        else:
            action = "Issue flood watch notification + monitor water levels every 30 minutes"

        rec_lines.append(
            f"**Priority {rank} — Cell {hid[:8]}… ({lat:.4f}°N, {lng:.4f}°E)**\n"
            f"  Risk Level: {level} | Resilience Score: {res:.3f}\n"
            f"  Primary Driver: {driver}\n"
            f"  Recommended Action: {action}\n"
            f"  ⚠ PENDING YOUR CONFIRMATION"
        )
        citations.append({
            "hex_id": hid,
            "resilience_score": res,
            "hazard_score": haz,
            "fragility_score": fra,
            "vulnerability_score": vul,
            "risk_level": level,
        })

    rec_text = "\n\n".join(rec_lines)

    response_text = (
        f"**TerraPulse Ops Copilot — Situation Report**\n\n"
        f"Based on the current Bengaluru Resilience Grid (live monsoon flood scenario), "
        f"here are the top-priority areas requiring immediate EOC attention:\n\n"
        f"{rec_text}\n\n"
        f"---\n"
        f"📋 **Officer Action Required**\n"
        f"All recommendations above are PENDING your confirmation. "
        f"Please review and confirm or override each action in the TerraPulse dashboard. "
        f"No resources have been dispatched. "
        f"Confirmation timeout: {settings.HUMAN_IN_THE_LOOP_CONFIRMATION_TIMEOUT_SECONDS // 60} minutes.\n\n"
        f"_This response was generated using live grid data. "
        f"Gemini AI integration is active — connect your API key in .env to enable AI-enhanced analysis._"
    )

    # Create a pending recommendation for the top cell
    rec_id = None
    pending_action = None
    if cells:
        top = cells[0]
        rec_id = str(uuid.uuid4())
        action_text = (
            f"Evacuate cell {top['hex_id']} (resilience={top['resilience_score']:.3f}, "
            f"hazard={top['hazard_score']:.3f}). Dispatch NDRF team and open emergency shelter."
        )
        pending_action = action_text
        _persist_recommendation(
            rec_id=rec_id,
            hex_id=top["hex_id"],
            action=action_text,
            rationale=(
                f"Cell scored {top['resilience_score']:.3f} resilience — "
                f"{top['risk_level']} risk driven by hazard={top['hazard_score']:.3f}, "
                f"fragility={top['fragility_score']:.3f}, vulnerability={top['vulnerability_score']:.3f}."
            ),
            citations=citations,
        )

    return {
        "response": response_text,
        "citations": citations,
        "recommendation_id": rec_id,
        "requires_confirmation": settings.HUMAN_IN_THE_LOOP_REQUIRED,
        "pending_action": pending_action,
    }


# ─────────────────────────────────────────────────────────────────────────────
# DB persistence helper
# ─────────────────────────────────────────────────────────────────────────────

def _persist_recommendation(
    rec_id: str,
    hex_id: str,
    action: str,
    rationale: str,
    citations: list[dict],
) -> None:
    """Write a PENDING recommendation to the DB."""
    try:
        insert_recommendation(
            {
                "rec_id": rec_id,
                "hex_id": hex_id,
                "action": action,
                "rationale": rationale,
                "citations": json.dumps(citations),
                "issued_at": datetime.utcnow().isoformat() + "Z",
                "status": "PENDING",
                "actioned_by": None,
                "override_reason": None,
                "actioned_at": None,
            }
        )
    except Exception as exc:
        logger.error("Failed to persist recommendation %s: %s", rec_id, exc)


# ─────────────────────────────────────────────────────────────────────────────
# Main agent entry point
# ─────────────────────────────────────────────────────────────────────────────

async def chat_ops_copilot(
    message: str,
    session_id: str,
    top_risk_cells: list[dict],
) -> dict:
    """
    Process a message from an EOC officer and return an Ops Copilot response.

    If a valid Gemini API key is configured, calls the Gemini API.
    Otherwise, returns a rich mock response built from real grid data.

    Parameters
    ----------
    message : str
        Officer's natural-language message / query.
    session_id : str
        Unique session ID for conversation continuity.
    top_risk_cells : list[dict]
        Top-N risk cells from the live grid (passed in from the route handler).

    Returns
    -------
    dict with keys:
        response            : str   — formatted text response
        citations           : list  — referenced grid cells
        recommendation_id   : str | None
        requires_confirmation : bool
        pending_action      : str | None
    """
    # ── Fallback to mock if no valid API key ──────────────────────────────
    if not settings.is_gemini_key_valid():
        logger.info("No valid Gemini API key — returning mock Ops Copilot response.")
        return _build_mock_response(message, top_risk_cells)

    # ── Build grid context string for the prompt ──────────────────────────
    grid_context = _format_grid_context(top_risk_cells)

    full_prompt = (
        f"LIVE GRID DATA (top risk cells):\n{grid_context}\n\n"
        f"OFFICER QUERY: {message}"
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
        return _build_mock_response(message, top_risk_cells)

    # ── Extract citations from top cells ──────────────────────────────────
    citations = [
        {
            "hex_id": c["hex_id"],
            "resilience_score": c.get("resilience_score"),
            "hazard_score": c.get("hazard_score"),
            "fragility_score": c.get("fragility_score"),
            "vulnerability_score": c.get("vulnerability_score"),
            "risk_level": c.get("risk_level"),
        }
        for c in top_risk_cells[:5]
    ]

    # ── Persist a pending recommendation for the top cell ────────────────
    rec_id = None
    pending_action = None
    if top_risk_cells:
        top = top_risk_cells[0]
        rec_id = str(uuid.uuid4())
        pending_action = (
            f"AI-recommended action for cell {top['hex_id']} "
            f"(resilience={top['resilience_score']:.3f}, level={top['risk_level']}): "
            f"Review AI response and confirm appropriate field action."
        )
        _persist_recommendation(
            rec_id=rec_id,
            hex_id=top["hex_id"],
            action=pending_action,
            rationale=response_text[:500],   # truncate for DB storage
            citations=citations,
        )

    return {
        "response": response_text,
        "citations": citations,
        "recommendation_id": rec_id,
        "requires_confirmation": settings.HUMAN_IN_THE_LOOP_REQUIRED,
        "pending_action": pending_action,
    }


def _format_grid_context(cells: list[dict]) -> str:
    """Format top risk cells into a compact text block for the prompt."""
    if not cells:
        return "No grid data available."

    lines = ["Rank | Hex ID (short) | Resilience | Hazard | Fragility | Vuln | Level"]
    lines.append("-" * 75)
    for i, c in enumerate(cells[:10], start=1):
        lines.append(
            f"{i:>4} | {c['hex_id'][:10]}… | "
            f"{c.get('resilience_score', 0):.3f}       | "
            f"{c.get('hazard_score', 0):.3f}   | "
            f"{c.get('fragility_score', 0):.3f}      | "
            f"{c.get('vulnerability_score', 0):.3f} | "
            f"{c.get('risk_level', 'N/A')}"
        )
    return "\n".join(lines)
