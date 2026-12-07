from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AI_TOOLS_DATA_DIR") or (_ROOT / "data"))
DB_PATH = DATA_DIR / "ai-tools.db"
AUDITS_DIR = DATA_DIR / "audits"
REPORTS_DIR = DATA_DIR / "reports"

SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
    id                 TEXT PRIMARY KEY,
    target             TEXT NOT NULL,
    include_path_probe INTEGER NOT NULL DEFAULT 0,
    status             TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    started_at         TEXT,
    finished_at        TEXT,
    error              TEXT,
    score              INTEGER,
    grade              TEXT,
    rating             TEXT,
    total_findings     INTEGER,
    counts_json        TEXT,
    result_path        TEXT,
    report_path        TEXT,
    report_generated_at TEXT,
    ai_status          TEXT NOT NULL DEFAULT 'idle',
    ai_error           TEXT,
    ai_requested_at    TEXT,
    ai_finished_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_audits_created_at ON audits (created_at DESC);
"""

MIGRATIONS = [
    ("ai_status", "TEXT NOT NULL DEFAULT 'idle'"),
    ("ai_error", "TEXT"),
    ("ai_requested_at", "TEXT"),
    ("ai_finished_at", "TEXT"),
]


def ensure_dirs() -> None:
    for directory in (DATA_DIR, AUDITS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


@contextmanager
def session():
    ensure_dirs()
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with session() as connection:
        connection.executescript(SCHEMA)
        _add_missing_columns(connection)


def _add_missing_columns(connection: sqlite3.Connection) -> None:
    """Tambahkan kolom baru pada database yang dibuat versi sebelumnya."""
    existing = {row["name"] for row in connection.execute("PRAGMA table_info(audits)")}
    for column, definition in MIGRATIONS:
        if column not in existing:
            connection.execute(f"ALTER TABLE audits ADD COLUMN {column} {definition}")
