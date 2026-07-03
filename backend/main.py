"""
TerraPulse — FastAPI Main Application
========================================
Entry point for the TerraPulse Disaster Resilience Intelligence Platform.
Bengaluru monsoon flood scenario — APAC Gen AI Academy Hackathon demo.

Start with:
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
or:
    python main.py
"""
import json
import logging
import os
import uuid
from datetime import datetime
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# ── Internal imports ─────────────────────────────────────────────────────────
from backend.config import settings
from backend.db.mock_db import (
    init_db,
    get_all_grid_cells,
    get_top_risk_cells,
    count_households,
    update_recommendation_status,
    get_pending_recommendation,
    upsert_citizen_session,
    get_citizen_session,
)
from backend.data.h3_grid import generate_bengaluru_grid
from backend.data.synthetic_data import (
    generate_hazard_scores,
    generate_fragility_scores,
    generate_vulnerability_scores,
    generate_citizen_reports,
)
from backend.data.scoring import compute_all_cells, get_benchmark_info
from backend.db.mock_db import upsert_grid_cell
from backend.agents.ops_copilot import chat_ops_copilot
from backend.agents.citizen_copilot import chat_citizen_copilot, get_nearest_shelter
from backend.agents.registrar import process_registration

# ─────────────────────────────────────────────────────────────────────────────
# Logging setup
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("terrapulse.main")

# ─────────────────────────────────────────────────────────────────────────────
# FastAPI application
# ─────────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="TerraPulse API",
    version="1.0.0",
    description=(
        "Disaster Resilience Intelligence Platform for Bengaluru. "
        "APAC Gen AI Academy Hackathon — powered by Gemini 2.0 Flash."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS — open for hackathon ─────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────────────────────────────────────
# Pydantic request / response models
# ─────────────────────────────────────────────────────────────────────────────


class OpsCopilotRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))


class ConfirmActionRequest(BaseModel):
    recommendation_id: str
    action: str = Field(..., pattern="^(confirm|override)$")
    override_reason: Optional[str] = None


class CitizenCopilotRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    language: Optional[str] = Field(default=None)
    location: Optional[str] = Field(default=None)


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    location_description: str = Field(..., min_length=2, max_length=500)
    mobility_need: Optional[str] = Field(default="none", max_length=200)
    medical_dependency: Optional[str] = Field(default="none", max_length=200)
    language: str = Field(default="en", max_length=10)
    consent: bool = Field(...)
    registered_by: Optional[str] = Field(default="NGO Field Worker", max_length=200)


# ─────────────────────────────────────────────────────────────────────────────
# Application startup — seed everything
# ─────────────────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup() -> None:
    """
    Bootstrap sequence:
    1. Initialise SQLite in-memory database
    2. Generate Bengaluru H3 hex grid
    3. Generate synthetic hazard / fragility / vulnerability scores
    4. Compute resilience scores and risk levels
    5. Insert all scored cells into the database
    6. Log startup summary
    """
    logger.info("=" * 60)
    logger.info("TerraPulse — starting up")
    logger.info("City: %s (%.4f°N, %.4f°E)", settings.SAMPLE_CITY, settings.SAMPLE_CITY_LAT, settings.SAMPLE_CITY_LNG)
    logger.info("Hazard scenario: %s", settings.ACTIVE_HAZARD_TYPE)
    logger.info("Gemini model: %s", settings.GEMINI_MODEL)
    logger.info("Gemini API key valid: %s", settings.is_gemini_key_valid())
    logger.info("Human-in-the-loop required: %s", settings.HUMAN_IN_THE_LOOP_REQUIRED)
    logger.info("=" * 60)

    # 1. Init DB
    init_db()
    logger.info("✓ SQLite in-memory database initialised")

    # 2. Generate H3 grid
    hex_cells = generate_bengaluru_grid()
    logger.info("✓ Generated %d H3 hex cells for %s", len(hex_cells), settings.SAMPLE_CITY)

    # 3. Generate scores
    hazard_scores = generate_hazard_scores(hex_cells)
    fragility_scores = generate_fragility_scores(hex_cells)
    vulnerability_scores = generate_vulnerability_scores(hex_cells, num_households=0)
    logger.info("✓ Synthetic sensor/social data generated")

    # 4. Compute resilience scores
    weights = {
        "hazard": settings.SCORE_WEIGHT_HAZARD,
        "fragility": settings.SCORE_WEIGHT_FRAGILITY,
        "vulnerability": settings.SCORE_WEIGHT_VULNERABILITY,
    }
    scored_cells = compute_all_cells(hex_cells, hazard_scores, fragility_scores, vulnerability_scores, weights)
    logger.info("✓ Resilience scores computed for %d cells", len(scored_cells))

    # 5. Insert into DB
    for cell in scored_cells:
        upsert_grid_cell(cell)
    logger.info("✓ Grid data seeded into database")

    # 6. Summary
    cells = get_all_grid_cells()
    critical = sum(1 for c in cells if c["risk_level"] == "CRITICAL")
    high = sum(1 for c in cells if c["risk_level"] == "HIGH")
    medium = sum(1 for c in cells if c["risk_level"] == "MEDIUM")
    low = sum(1 for c in cells if c["risk_level"] == "LOW")

    logger.info(
        "Grid summary — CRITICAL: %d | HIGH: %d | MEDIUM: %d | LOW: %d",
        critical, high, medium, low,
    )
    logger.info("=" * 60)
    logger.info("TerraPulse API ready at http://0.0.0.0:8000")
    logger.info("API docs: http://localhost:8000/docs")
    logger.info("=" * 60)


# ─────────────────────────────────────────────────────────────────────────────
# API Routes
# ─────────────────────────────────────────────────────────────────────────────


# ── GET /api/health ───────────────────────────────────────────────────────────
@app.get("/api/health", tags=["system"])
async def health_check():
    """Simple liveness probe."""
    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "service": "TerraPulse API",
        "version": "1.0.0",
        "city": settings.SAMPLE_CITY,
        "gemini_connected": settings.is_gemini_key_valid(),
    }


# ── GET /api/grid ─────────────────────────────────────────────────────────────
@app.get("/api/grid", tags=["grid"])
async def get_grid():
    """
    Return all scored hex cells for the Bengaluru resilience grid.

    Response shape:
        {cells: [{hex_id, lat, lng, resilience_score, hazard_score,
                  fragility_score, vulnerability_score, risk_level, active_alerts}]}
    """
    try:
        cells = get_all_grid_cells()
        # Parse active_alerts JSON string back to list for frontend convenience
        for cell in cells:
            try:
                cell["active_alerts"] = json.loads(cell.get("active_alerts", "[]"))
            except (json.JSONDecodeError, TypeError):
                cell["active_alerts"] = []
        return {"cells": cells}
    except Exception as exc:
        logger.error("GET /api/grid error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── GET /api/top-risks ────────────────────────────────────────────────────────
@app.get("/api/top-risks", tags=["grid"])
async def get_top_risks():
    """
    Return the top 10 highest-risk cells with reasoning and key factors.

    Response shape:
        {risks: [{hex_id, resilience_score, risk_level, reason, lat, lng, key_factors}]}
    """
    try:
        top_cells = get_top_risk_cells(n=10)
        risks = []
        for cell in top_cells:
            # Determine primary driver
            haz = cell.get("hazard_score", 0.0)
            fra = cell.get("fragility_score", 0.0)
            vul = cell.get("vulnerability_score", 0.0)

            if haz >= fra and haz >= vul:
                primary_driver = "hazard"
                reason = (
                    f"Extreme flood hazard ({haz:.2f}) driven by proximity to Bellandur lake "
                    f"and storm-drain overflow along Outer Ring Road."
                )
            elif fra >= vul:
                primary_driver = "fragility"
                reason = (
                    f"High structural fragility ({fra:.2f}) — older buildings, narrow lanes, "
                    f"and inadequate drainage in this zone increase damage probability."
                )
            else:
                primary_driver = "vulnerability"
                reason = (
                    f"High social vulnerability ({vul:.2f}) — dense informal settlements, "
                    f"limited mobility residents, and insufficient early-warning reach."
                )

            risks.append({
                "hex_id": cell["hex_id"],
                "lat": cell["lat"],
                "lng": cell["lng"],
                "resilience_score": cell["resilience_score"],
                "risk_level": cell["risk_level"],
                "reason": reason,
                "key_factors": {
                    "hazard_score": haz,
                    "fragility_score": fra,
                    "vulnerability_score": vul,
                    "primary_driver": primary_driver,
                },
                "active_alerts": json.loads(cell.get("active_alerts", "[]")),
            })

        return {"risks": risks}
    except Exception as exc:
        logger.error("GET /api/top-risks error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── GET /api/stats ────────────────────────────────────────────────────────────
@app.get("/api/stats", tags=["grid"])
async def get_stats():
    """
    Return dashboard summary statistics.

    Response shape:
        {total_cells, high_risk, medium_risk, low_risk,
         registered_households, last_updated, benchmark}
    """
    try:
        cells = get_all_grid_cells()
        total = len(cells)
        critical = sum(1 for c in cells if c["risk_level"] == "CRITICAL")
        high = sum(1 for c in cells if c["risk_level"] == "HIGH")
        medium = sum(1 for c in cells if c["risk_level"] == "MEDIUM")
        low = sum(1 for c in cells if c["risk_level"] == "LOW")

        households = count_households()
        last_updated = cells[0]["updated_at"] if cells else datetime.utcnow().isoformat() + "Z"
        benchmark = get_benchmark_info()

        return {
            "total_cells": total,
            "critical_risk": critical,
            "high_risk": high,
            "medium_risk": medium,
            "low_risk": low,
            "registered_households": households,
            "last_updated": last_updated,
            "benchmark": benchmark,
            "city": settings.SAMPLE_CITY,
            "active_hazard": settings.ACTIVE_HAZARD_TYPE,
            "gemini_model": settings.GEMINI_MODEL,
        }
    except Exception as exc:
        logger.error("GET /api/stats error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── POST /api/ops-copilot ─────────────────────────────────────────────────────
@app.post("/api/ops-copilot", tags=["agents"])
async def ops_copilot_endpoint(body: OpsCopilotRequest):
    """
    Send a message to the Ops Copilot (EOC officer interface).

    Human-in-the-loop:  All recommendations are logged as PENDING.
    The officer must confirm via POST /api/confirm-action.

    Request:  {message, session_id}
    Response: {response, citations, recommendation_id, requires_confirmation, pending_action}
    """
    try:
        top_cells = get_top_risk_cells(n=10)
        result = await chat_ops_copilot(
            message=body.message,
            session_id=body.session_id,
            top_risk_cells=top_cells,
        )
        return result
    except Exception as exc:
        logger.error("POST /api/ops-copilot error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── POST /api/confirm-action ──────────────────────────────────────────────────
@app.post("/api/confirm-action", tags=["agents"])
async def confirm_action(body: ConfirmActionRequest):
    """
    Human officer confirms or overrides a pending Ops Copilot recommendation.

    Action values:
        'confirm'  → status set to CONFIRMED
        'override' → status set to OVERRIDDEN (override_reason required)

    Request:  {recommendation_id, action, override_reason?}
    Response: {status, logged_at, recommendation_id, message}
    """
    try:
        rec = get_pending_recommendation(body.recommendation_id)
        if rec is None:
            raise HTTPException(
                status_code=404,
                detail=f"Recommendation '{body.recommendation_id}' not found.",
            )

        if rec["status"] not in ("PENDING",):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Recommendation '{body.recommendation_id}' is already in state '{rec['status']}'. "
                    f"Only PENDING recommendations can be confirmed or overridden."
                ),
            )

        if body.action == "override" and not body.override_reason:
            raise HTTPException(
                status_code=422,
                detail="override_reason is required when action is 'override'.",
            )

        new_status = "CONFIRMED" if body.action == "confirm" else "OVERRIDDEN"
        logged_at = datetime.utcnow().isoformat() + "Z"

        update_recommendation_status(
            rec_id=body.recommendation_id,
            status=new_status,
            actioned_by="EOC Officer",   # In production: extract from auth token
            override_reason=body.override_reason if body.action == "override" else None,
        )

        message_map = {
            "CONFIRMED": (
                "✅ Action confirmed and logged. Field teams will be notified. "
                "This action is now part of the official EOC incident record."
            ),
            "OVERRIDDEN": (
                f"⚠️ Recommendation overridden. Reason recorded: '{body.override_reason}'. "
                f"No automated action will be taken. Override logged for audit."
            ),
        }

        logger.info(
            "Recommendation %s → %s (action=%s)",
            body.recommendation_id[:8],
            new_status,
            body.action,
        )

        return {
            "status": new_status,
            "recommendation_id": body.recommendation_id,
            "logged_at": logged_at,
            "message": message_map[new_status],
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error("POST /api/confirm-action error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── POST /api/citizen-copilot ─────────────────────────────────────────────────
@app.post("/api/citizen-copilot", tags=["agents"])
async def citizen_copilot_endpoint(body: CitizenCopilotRequest):
    """
    Send a message to the Citizen Copilot (multilingual resident interface).

    Responds in the user's language with hyperlocal safety guidance.

    Request:  {message, session_id, language?, location?}
    Response: {response, hex_id, shelter_info}
    """
    try:
        # ── Resolve language ──────────────────────────────────────────────
        lang = body.language or settings.CITIZEN_COPILOT_DEFAULT_LANGUAGE

        # ── Try to resolve location to grid cell ──────────────────────────
        # Check if session has a known hex_id, else pick the highest risk
        # cell near the described location as a proxy
        hex_id = None
        grid_context: dict = {}

        # Look up existing session
        session = get_citizen_session(body.session_id)
        if session and session.get("hex_id"):
            hex_id = session["hex_id"]

        # If location is provided, do a rough geocode
        if body.location and not hex_id:
            import h3 as h3lib
            from backend.agents.registrar import _geocode_location
            try:
                lat, lng = _geocode_location(body.location)
                hex_id = h3lib.latlng_to_cell(lat, lng, settings.H3_RESOLUTION)
            except Exception:
                hex_id = None

        # Pull cell data for context
        if hex_id:
            all_cells = get_all_grid_cells()
            cell_map = {c["hex_id"]: c for c in all_cells}
            cell_data = cell_map.get(hex_id)
            if cell_data:
                grid_context = {
                    "hex_id": hex_id,
                    "lat": cell_data["lat"],
                    "lng": cell_data["lng"],
                    "risk_level": cell_data["risk_level"],
                    "resilience_score": cell_data["resilience_score"],
                    "hazard_score": cell_data["hazard_score"],
                    "active_alerts": json.loads(cell_data.get("active_alerts", "[]")),
                }

        # Fallback grid context from top risk cell
        if not grid_context:
            top = get_top_risk_cells(n=1)
            if top:
                c = top[0]
                grid_context = {
                    "hex_id": c["hex_id"],
                    "lat": c["lat"],
                    "lng": c["lng"],
                    "risk_level": c["risk_level"],
                    "resilience_score": c["resilience_score"],
                    "hazard_score": c["hazard_score"],
                    "active_alerts": json.loads(c.get("active_alerts", "[]")),
                }

        result = await chat_citizen_copilot(
            message=body.message,
            session_id=body.session_id,
            language=lang,
            location=body.location,
            grid_context=grid_context,
        )
        return result

    except Exception as exc:
        logger.error("POST /api/citizen-copilot error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── POST /api/register ────────────────────────────────────────────────────────
@app.post("/api/register", tags=["registry"])
async def register_household(body: RegisterRequest):
    """
    Register a vulnerable household (NGO field worker interface).

    Consent is mandatory. Location is geocoded to the nearest H3 cell.
    Vulnerability score for that cell is updated upon registration.

    Request:  {name, location_description, mobility_need, medical_dependency,
               language, consent, registered_by}
    Response: {household_id, status, hex_id, confirmation_message}
    """
    try:
        result = await process_registration(body.model_dump())
        return result
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as exc:
        logger.error("POST /api/register error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── GET /api/benchmark ────────────────────────────────────────────────────────
@app.get("/api/benchmark", tags=["system"])
async def get_benchmark():
    """Return GPU vs CPU benchmark metrics for the demo scoring narrative."""
    return get_benchmark_info()


# ── GET /api/citizen-reports ──────────────────────────────────────────────────
@app.get("/api/citizen-reports", tags=["grid"])
async def get_citizen_reports():
    """Return synthetic citizen reports for the demo feed."""
    return {"reports": generate_citizen_reports()}


# ─────────────────────────────────────────────────────────────────────────────
# Global error handler
# ─────────────────────────────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "path": str(request.url.path)},
    )


# ─────────────────────────────────────────────────────────────────────────────
# Static frontend mount
# ─────────────────────────────────────────────────────────────────────────────

_FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
    logger.info("Frontend mounted from: %s", os.path.abspath(_FRONTEND_DIR))
else:
    logger.info("No frontend/ directory found — API-only mode (docs at /docs)")


# ─────────────────────────────────────────────────────────────────────────────
# Direct run
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
