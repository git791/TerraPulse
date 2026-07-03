"""
TerraPulse — SQLite in-memory database layer
All tables are created fresh on startup; data is regenerated each run.
"""
import sqlite3
import json
import threading
from datetime import datetime
from typing import Optional

# ── Single shared in-memory connection (thread-safe via check_same_thread=False) ──
_connection: Optional[sqlite3.Connection] = None
_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Connection management
# ---------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    """Return the shared in-memory SQLite connection."""
    global _connection
    if _connection is None:
        raise RuntimeError("Database not initialised — call init_db() first.")
    return _connection


def init_db() -> None:
    """Create all tables in the shared in-memory SQLite database."""
    global _connection
    with _lock:
        _connection = sqlite3.connect(":memory:", check_same_thread=False)
        _connection.row_factory = sqlite3.Row   # allow dict-like access
        _create_tables(_connection)


def _create_tables(conn: sqlite3.Connection) -> None:
    """DDL for all TerraPulse tables."""
    cursor = conn.cursor()

    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS grid_features (
            hex_id          TEXT PRIMARY KEY,
            lat             REAL NOT NULL,
            lng             REAL NOT NULL,
            hazard_score    REAL NOT NULL DEFAULT 0.0,
            fragility_score REAL NOT NULL DEFAULT 0.0,
            vulnerability_score REAL NOT NULL DEFAULT 0.0,
            resilience_score    REAL NOT NULL DEFAULT 0.0,
            risk_level      TEXT NOT NULL DEFAULT 'LOW',
            active_alerts   TEXT NOT NULL DEFAULT '[]',
            updated_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS accessibility_registry (
            household_id        TEXT PRIMARY KEY,
            name                TEXT NOT NULL,
            location_description TEXT NOT NULL,
            mobility_need       TEXT,
            medical_dependency  TEXT,
            language            TEXT NOT NULL DEFAULT 'en',
            consent             INTEGER NOT NULL DEFAULT 0,
            registered_by       TEXT,
            hex_id              TEXT,
            created_at          TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS recommendations_log (
            rec_id          TEXT PRIMARY KEY,
            hex_id          TEXT,
            action          TEXT NOT NULL,
            rationale       TEXT,
            citations       TEXT NOT NULL DEFAULT '[]',
            issued_at       TEXT NOT NULL,
            status          TEXT NOT NULL DEFAULT 'PENDING',
            actioned_by     TEXT,
            override_reason TEXT,
            actioned_at     TEXT
        );

        CREATE TABLE IF NOT EXISTS citizen_sessions (
            session_id  TEXT PRIMARY KEY,
            language    TEXT NOT NULL DEFAULT 'en',
            hex_id      TEXT,
            created_at  TEXT NOT NULL
        );
        """
    )
    conn.commit()


# ---------------------------------------------------------------------------
# grid_features helpers
# ---------------------------------------------------------------------------

def upsert_grid_cell(data: dict) -> None:
    """Insert or replace a grid cell record."""
    conn = get_db()
    with _lock:
        conn.execute(
            """
            INSERT OR REPLACE INTO grid_features
                (hex_id, lat, lng, hazard_score, fragility_score, vulnerability_score,
                 resilience_score, risk_level, active_alerts, updated_at)
            VALUES
                (:hex_id, :lat, :lng, :hazard_score, :fragility_score, :vulnerability_score,
                 :resilience_score, :risk_level, :active_alerts, :updated_at)
            """,
            data,
        )
        conn.commit()


def get_all_grid_cells() -> list[dict]:
    """Return all grid cells as a list of dicts."""
    conn = get_db()
    cursor = conn.execute("SELECT * FROM grid_features ORDER BY resilience_score DESC")
    return [dict(row) for row in cursor.fetchall()]


def get_top_risk_cells(n: int = 10) -> list[dict]:
    """Return the top-N cells sorted by resilience_score descending (highest risk first)."""
    conn = get_db()
    cursor = conn.execute(
        "SELECT * FROM grid_features ORDER BY resilience_score DESC LIMIT ?", (n,)
    )
    return [dict(row) for row in cursor.fetchall()]


# ---------------------------------------------------------------------------
# recommendations_log helpers
# ---------------------------------------------------------------------------

def insert_recommendation(rec: dict) -> None:
    """Persist a new recommendation record (status defaults to PENDING)."""
    conn = get_db()
    with _lock:
        conn.execute(
            """
            INSERT INTO recommendations_log
                (rec_id, hex_id, action, rationale, citations, issued_at, status,
                 actioned_by, override_reason, actioned_at)
            VALUES
                (:rec_id, :hex_id, :action, :rationale, :citations, :issued_at, :status,
                 :actioned_by, :override_reason, :actioned_at)
            """,
            rec,
        )
        conn.commit()


def update_recommendation_status(
    rec_id: str,
    status: str,
    actioned_by: Optional[str] = None,
    override_reason: Optional[str] = None,
) -> None:
    """Update the status of an existing recommendation."""
    conn = get_db()
    actioned_at = datetime.utcnow().isoformat() + "Z"
    with _lock:
        conn.execute(
            """
            UPDATE recommendations_log
               SET status = ?,
                   actioned_by = ?,
                   override_reason = ?,
                   actioned_at = ?
             WHERE rec_id = ?
            """,
            (status, actioned_by, override_reason, actioned_at, rec_id),
        )
        conn.commit()


def get_pending_recommendation(rec_id: str) -> Optional[dict]:
    """Fetch a single recommendation by ID; returns None if not found."""
    conn = get_db()
    cursor = conn.execute(
        "SELECT * FROM recommendations_log WHERE rec_id = ?", (rec_id,)
    )
    row = cursor.fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# accessibility_registry helpers
# ---------------------------------------------------------------------------

def insert_household(data: dict) -> None:
    """Insert a new household registration."""
    conn = get_db()
    with _lock:
        conn.execute(
            """
            INSERT INTO accessibility_registry
                (household_id, name, location_description, mobility_need, medical_dependency,
                 language, consent, registered_by, hex_id, created_at)
            VALUES
                (:household_id, :name, :location_description, :mobility_need, :medical_dependency,
                 :language, :consent, :registered_by, :hex_id, :created_at)
            """,
            data,
        )
        conn.commit()


def count_households() -> int:
    """Return total registered households."""
    conn = get_db()
    cursor = conn.execute("SELECT COUNT(*) FROM accessibility_registry")
    return cursor.fetchone()[0]


# ---------------------------------------------------------------------------
# citizen_sessions helpers
# ---------------------------------------------------------------------------

def upsert_citizen_session(session_id: str, language: str, hex_id: Optional[str]) -> None:
    """Create or update a citizen chat session."""
    conn = get_db()
    created_at = datetime.utcnow().isoformat() + "Z"
    with _lock:
        conn.execute(
            """
            INSERT INTO citizen_sessions (session_id, language, hex_id, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                language = excluded.language,
                hex_id   = COALESCE(excluded.hex_id, citizen_sessions.hex_id)
            """,
            (session_id, language, hex_id, created_at),
        )
        conn.commit()


def get_citizen_session(session_id: str) -> Optional[dict]:
    """Retrieve a citizen session by ID; returns None if not found."""
    conn = get_db()
    cursor = conn.execute(
        "SELECT * FROM citizen_sessions WHERE session_id = ?", (session_id,)
    )
    row = cursor.fetchone()
    return dict(row) if row else None
