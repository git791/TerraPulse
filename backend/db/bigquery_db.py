"""
TerraPulse — Google BigQuery Database Layer
Handles direct read/writes to Google Cloud BigQuery when USE_BIGQUERY=true.
Uses Application Default Credentials (ADC).
"""
import os
import json
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from google.cloud import bigquery
from google.api_core.exceptions import NotFound
from backend.config import settings

logger = logging.getLogger("terrapulse.bigquery")

# ── Client Initialisation ───────────────────────────────────────────────────
_client: Optional[bigquery.Client] = None
DATASET_ID = "terrapulse"

def get_bq_client() -> bigquery.Client:
    """Return the shared BigQuery client instance."""
    global _client
    if _client is None:
        # Project is inferred automatically from ADC environment or settings
        _client = bigquery.Client(project=settings.GCP_PROJECT_ID)
    return _client


def init_bq() -> None:
    """Create BigQuery dataset and tables if they do not exist."""
    client = get_bq_client()
    dataset_ref = client.dataset(DATASET_ID)
    
    # 1. Create Dataset if not exists
    try:
        client.get_dataset(dataset_ref)
        logger.info(f"BigQuery dataset '{DATASET_ID}' already exists.")
    except NotFound:
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = "US"  # Default location
        client.create_dataset(dataset)
        logger.info(f"✓ Created BigQuery dataset '{DATASET_ID}'")

    # 2. Define Table Schemas
    schemas = {
        "grid_features": [
            bigquery.SchemaField("hex_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("lat", "FLOAT64", mode="REQUIRED"),
            bigquery.SchemaField("lng", "FLOAT64", mode="REQUIRED"),
            bigquery.SchemaField("hazard_score", "FLOAT64", mode="REQUIRED"),
            bigquery.SchemaField("fragility_score", "FLOAT64", mode="REQUIRED"),
            bigquery.SchemaField("vulnerability_score", "FLOAT64", mode="REQUIRED"),
            bigquery.SchemaField("resilience_score", "FLOAT64", mode="REQUIRED"),
            bigquery.SchemaField("risk_level", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("active_alerts", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "STRING", mode="REQUIRED"),
        ],
        "accessibility_registry": [
            bigquery.SchemaField("household_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("location_description", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("mobility_need", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("medical_dependency", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("language", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("consent", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("registered_by", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("hex_id", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("created_at", "STRING", mode="REQUIRED"),
        ],
        "recommendations_log": [
            bigquery.SchemaField("rec_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("hex_id", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("action", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("rationale", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("citations", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("issued_at", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("actioned_by", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("override_reason", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("actioned_at", "STRING", mode="NULLABLE"),
        ],
        "citizen_sessions": [
            bigquery.SchemaField("session_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("language", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("hex_id", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("created_at", "STRING", mode="REQUIRED"),
        ]
    }

    # 3. Create Tables if not exists
    for table_name, schema in schemas.items():
        table_ref = dataset_ref.table(table_name)
        try:
            client.get_table(table_ref)
            logger.info(f"BigQuery table '{table_name}' already exists.")
        except NotFound:
            table = bigquery.Table(table_ref, schema=schema)
            client.create_table(table)
            logger.info(f"✓ Created BigQuery table '{table_name}'")


# ── grid_features helpers ───────────────────────────────────────────────────

def upsert_grid_cell_bq(data: dict) -> None:
    """Insert or replace a grid cell record in BigQuery."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.grid_features"

    # Delete existing row if it exists (simplest merge logic for a hackathon)
    delete_query = f"DELETE FROM `{table_id}` WHERE hex_id = '{data['hex_id']}'"
    client.query(delete_query).result()

    # Insert new row
    errors = client.insert_rows_json(table_id, [data])
    if errors:
        raise RuntimeError(f"Failed to insert row to BigQuery: {errors}")


def get_all_grid_cells_bq() -> List[Dict[str, Any]]:
    """Return all grid cells sorted by resilience_score descending."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.grid_features"
    query = f"SELECT * FROM `{table_id}` ORDER BY resilience_score DESC"
    query_job = client.query(query)
    results = query_job.result()
    return [dict(row) for row in results]


def get_top_risk_cells_bq(n: int = 10) -> List[Dict[str, Any]]:
    """Return top-N cells sorted by resilience_score descending."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.grid_features"
    query = f"SELECT * FROM `{table_id}` ORDER BY resilience_score DESC LIMIT {n}"
    query_job = client.query(query)
    results = query_job.result()
    return [dict(row) for row in results]


# ── recommendations_log helpers ─────────────────────────────────────────────

def insert_recommendation_bq(rec: dict) -> None:
    """Persist a new recommendation record in BigQuery."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.recommendations_log"
    errors = client.insert_rows_json(table_id, [rec])
    if errors:
        raise RuntimeError(f"Failed to insert recommendation to BigQuery: {errors}")


def update_recommendation_status_bq(
    rec_id: str,
    status: str,
    actioned_by: Optional[str] = None,
    override_reason: Optional[str] = None,
) -> None:
    """Update the status of an existing recommendation."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.recommendations_log"
    actioned_at = datetime.utcnow().isoformat() + "Z"

    # BigQuery DML Update
    actioned_by_val = f"'{actioned_by}'" if actioned_by else "NULL"
    override_reason_val = f"'{override_reason}'" if override_reason else "NULL"

    query = f"""
        UPDATE `{table_id}`
        SET status = '{status}',
            actioned_by = {actioned_by_val},
            override_reason = {override_reason_val},
            actioned_at = '{actioned_at}'
        WHERE rec_id = '{rec_id}'
    """
    client.query(query).result()


def get_pending_recommendation_bq(rec_id: str) -> Optional[Dict[str, Any]]:
    """Fetch a single recommendation by ID; returns None if not found."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.recommendations_log"
    query = f"SELECT * FROM `{table_id}` WHERE rec_id = '{rec_id}' LIMIT 1"
    query_job = client.query(query)
    results = list(query_job.result())
    return dict(results[0]) if results else None


# ── accessibility_registry helpers ──────────────────────────────────────────

def insert_household_bq(data: dict) -> None:
    """Insert a new household registration into BigQuery."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.accessibility_registry"
    errors = client.insert_rows_json(table_id, [data])
    if errors:
        raise RuntimeError(f"Failed to insert household to BigQuery: {errors}")


def count_households_bq() -> int:
    """Return total registered households."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.accessibility_registry"
    query = f"SELECT COUNT(*) as cnt FROM `{table_id}`"
    query_job = client.query(query)
    results = list(query_job.result())
    return results[0]["cnt"] if results else 0


# ── citizen_sessions helpers ────────────────────────────────────────────────

def upsert_citizen_session_bq(session_id: str, language: str, hex_id: Optional[str]) -> None:
    """Create or update a citizen chat session in BigQuery."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.citizen_sessions"
    created_at = datetime.utcnow().isoformat() + "Z"

    # Merge / Upsert via simple delete then insert for a hackathon grid
    delete_query = f"DELETE FROM `{table_id}` WHERE session_id = '{session_id}'"
    client.query(delete_query).result()

    data = {
        "session_id": session_id,
        "language": language,
        "hex_id": hex_id,
        "created_at": created_at
    }
    errors = client.insert_rows_json(table_id, [data])
    if errors:
        raise RuntimeError(f"Failed to upsert citizen session to BigQuery: {errors}")


def get_citizen_session_bq(session_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a citizen session by ID; returns None if not found."""
    client = get_bq_client()
    table_id = f"{settings.GCP_PROJECT_ID}.{DATASET_ID}.citizen_sessions"
    query = f"SELECT * FROM `{table_id}` WHERE session_id = '{session_id}' LIMIT 1"
    query_job = client.query(query)
    results = list(query_job.result())
    return dict(results[0]) if results else None
