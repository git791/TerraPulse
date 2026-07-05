"""
TerraPulse Backend Configuration
Loads all settings from environment variables (via .env file).
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project root (one level above backend/)
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path)


class Settings:
    """Central settings object — read from environment variables with sensible defaults."""

    # ── Gemini AI ──────────────────────────────────────────────────────────────
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    # ── Database ───────────────────────────────────────────────────────────────
    USE_BIGQUERY: bool = os.getenv("USE_BIGQUERY", "false").lower() == "true"
    GCP_PROJECT_ID: str = os.getenv("GCP_PROJECT_ID", "pulse-499910")

    # ── Human-in-the-Loop ──────────────────────────────────────────────────────
    HUMAN_IN_THE_LOOP_REQUIRED: bool = (
        os.getenv("HUMAN_IN_THE_LOOP_REQUIRED", "true").lower() == "true"
    )
    HUMAN_IN_THE_LOOP_CONFIRMATION_TIMEOUT_SECONDS: int = int(
        os.getenv("HUMAN_IN_THE_LOOP_CONFIRMATION_TIMEOUT_SECONDS", "300")
    )

    # ── City / Geography ───────────────────────────────────────────────────────
    SAMPLE_CITY: str = os.getenv("SAMPLE_CITY", "Bengaluru")
    SAMPLE_CITY_LAT: float = float(os.getenv("SAMPLE_CITY_LAT", "12.9716"))
    SAMPLE_CITY_LNG: float = float(os.getenv("SAMPLE_CITY_LNG", "77.5946"))

    # ── H3 Grid ────────────────────────────────────────────────────────────────
    H3_RESOLUTION: int = int(os.getenv("H3_RESOLUTION", "9"))

    # ── Scoring Weights ────────────────────────────────────────────────────────
    SCORE_WEIGHT_HAZARD: float = float(os.getenv("SCORE_WEIGHT_HAZARD", "0.45"))
    SCORE_WEIGHT_FRAGILITY: float = float(os.getenv("SCORE_WEIGHT_FRAGILITY", "0.30"))
    SCORE_WEIGHT_VULNERABILITY: float = float(
        os.getenv("SCORE_WEIGHT_VULNERABILITY", "0.25")
    )

    # ── Citizen Copilot ────────────────────────────────────────────────────────
    CITIZEN_COPILOT_DEFAULT_LANGUAGE: str = os.getenv(
        "CITIZEN_COPILOT_DEFAULT_LANGUAGE", "en"
    )

    # ── Hazard Scenario ────────────────────────────────────────────────────────
    ACTIVE_HAZARD_TYPE: str = os.getenv("ACTIVE_HAZARD_TYPE", "flood")

    def is_gemini_key_valid(self) -> bool:
        """Return True if the Gemini API key looks real (not empty/placeholder)."""
        placeholders = {"", "YOUR_GEMINI_API_KEY", "your-api-key", "REPLACE_ME"}
        return bool(self.GEMINI_API_KEY) and self.GEMINI_API_KEY not in placeholders


settings = Settings()
