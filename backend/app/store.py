"""PostgreSQL persistence for Trackora reports."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://trackora:trackora@127.0.0.1:5433/trackora",
)

_CREATE_REPORTS = """
CREATE TABLE IF NOT EXISTS reports (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    duration_seconds DOUBLE PRECISION NOT NULL,
    frames_analyzed INTEGER NOT NULL,
    potholes_detected INTEGER NOT NULL,
    max_confidence DOUBLE PRECISION NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High')),
    detections JSONB NOT NULL,
    thumbnail_url TEXT
)
"""

_CREATE_INDEX = """
CREATE INDEX IF NOT EXISTS reports_created_at_idx ON reports (created_at DESC)
"""


def _connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db() -> None:
    """Create the reports table and index if they are missing."""
    with _connect() as conn:
        conn.execute(_CREATE_REPORTS)
        conn.execute('ALTER TABLE reports ADD COLUMN IF NOT EXISTS evidence_timestamp DOUBLE PRECISION')
        conn.execute('ALTER TABLE reports ADD COLUMN IF NOT EXISTS detector TEXT')
        conn.execute(_CREATE_INDEX)


def create_report(
    *,
    duration_seconds: float,
    frames_analyzed: int,
    potholes_detected: int,
    max_confidence: float,
    severity: str,
    detections: list[dict[str, Any]],
    latitude: float | None,
    longitude: float | None,
    thumbnail_url: str | None,
    evidence_timestamp: float | None = None,
    detector: str | None = None,
) -> dict[str, Any]:
    """Insert one report and return its id and server timestamp."""
    with _connect() as conn:
        row = conn.execute(
            """
            INSERT INTO reports (
                latitude, longitude, duration_seconds, frames_analyzed,
                potholes_detected, max_confidence, severity, detections, thumbnail_url,
                evidence_timestamp, detector
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, created_at
            """,
            (
                latitude,
                longitude,
                duration_seconds,
                frames_analyzed,
                potholes_detected,
                max_confidence,
                severity,
                Jsonb(detections),
                thumbnail_url,
                evidence_timestamp,
                detector,
            ),
        ).fetchone()
        if row is None:
            raise RuntimeError("The report insert did not return a row.")
    return row


def list_reports(limit: int = 50) -> list[dict[str, Any]]:
    """Return the newest reports first."""
    with _connect() as conn:
        return conn.execute(
            """
            SELECT id, created_at, latitude, longitude, duration_seconds,
                   frames_analyzed, potholes_detected, max_confidence,
                   severity, thumbnail_url, detections, evidence_timestamp, detector
            FROM reports
            ORDER BY created_at DESC, id DESC
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
