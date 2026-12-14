import json
import os
import sqlite3
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATABASE = Path(os.environ.get("CAREERPILOT_DATABASE", str(ROOT / "data" / "careerpilot.sqlite3")))

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "Soham Khan",
    "degree": "B.Tech",
    "branch": "Electronics and Communication Engineering",
    "institution": "Institute of Engineering & Management, Kolkata",
    "current_year": "Third year",
    "graduation_year": 2028,
    "country": "India",
    "preferred_locations": [
        "Kolkata", "Bengaluru", "Hyderabad", "Pune", "Chennai",
        "Delhi NCR", "Remote",
    ],
    "skills": [
        "RF engineering", "Antenna engineering", "CST Microwave Studio",
        "ANSYS HFSS", "Microwave simulation", "Electromagnetic simulation",
        "Radar systems", "5G/6G", "Wireless communication", "Embedded C",
        "C/C++", "Arduino", "Microcontrollers", "IoT", "Sensors", "PCB design",
        "Hardware debugging", "Firmware development", "Digital design",
        "Verilog HDL", "RTL design", "FPGA", "Semiconductor device physics",
        "IC design", "ASIC design", "Verification", "Python", "TensorFlow",
        "AI/ML", "Data analytics", "Computer vision", "GraphRAG",
        "Backend development", "Rust", "DSP", "Telecom R&D",
        "Data centre operations", "Electronics R&D", "Semiconductor research",
    ],
    "interests": [
        "RF and Microwave Engineering", "Embedded and Electronics",
        "VLSI and Semiconductor", "Software and AI", "DSP",
        "Telecom R&D", "Data centre operations", "Electronics R&D",
        "Semiconductor research",
    ],
    "academic_score": None,
    "academic_score_type": "CGPA",
}


def connect() -> sqlite3.Connection:
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize() -> None:
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                data_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS opportunities (
                id TEXT PRIMARY KEY,
                fingerprint TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                status TEXT NOT NULL,
                date_found TEXT NOT NULL,
                last_verified TEXT,
                source_reliability TEXT NOT NULL DEFAULT 'C',
                source_evidence TEXT,
                details_json TEXT NOT NULL,
                eligibility TEXT NOT NULL,
                eligibility_reason TEXT NOT NULL,
                match_score INTEGER NOT NULL,
                match_notes TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS opportunities_status_idx ON opportunities(status);
            CREATE INDEX IF NOT EXISTS opportunities_deadline_idx
                ON opportunities(json_extract(details_json, '$.deadline'));
            CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY,
                opportunity_id TEXT NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
                date_applied TEXT,
                resume_used TEXT NOT NULL DEFAULT 'Not specified',
                cover_letter TEXT NOT NULL DEFAULT 'Not specified',
                application_id TEXT NOT NULL DEFAULT 'Not specified',
                confirmation_received INTEGER NOT NULL DEFAULT 0,
                follow_up_date TEXT,
                status TEXT NOT NULL DEFAULT 'Discovered',
                interview_date TEXT,
                outcome TEXT NOT NULL DEFAULT 'Not specified',
                notes TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS discovery_runs (
                id TEXT PRIMARY KEY,
                source_name TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                discovered_count INTEGER NOT NULL DEFAULT 0,
                new_count INTEGER NOT NULL DEFAULT 0,
                error TEXT
            );
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS daily_reports (
                id TEXT PRIMARY KEY,
                report_date TEXT NOT NULL UNIQUE,
                data_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                occurred_at TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                summary TEXT NOT NULL
            );
            """
        )
        if db.execute("SELECT 1 FROM profile WHERE id = 1").fetchone() is None:
            from datetime import datetime, timezone
            db.execute(
                "INSERT INTO profile (id, data_json, updated_at) VALUES (1, ?, ?)",
                (json.dumps(DEFAULT_PROFILE), datetime.now(timezone.utc).isoformat()),
            )


def log_event(db: sqlite3.Connection, action: str, entity_type: str, entity_id: str, summary: str) -> None:
    from datetime import datetime, timezone
    db.execute(
        "INSERT INTO audit_log (occurred_at, action, entity_type, entity_id, summary) VALUES (?, ?, ?, ?, ?)",
        (datetime.now(timezone.utc).isoformat(), action, entity_type, entity_id, summary),
    )
