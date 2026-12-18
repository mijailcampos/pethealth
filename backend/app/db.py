"""SQLite connection and schema.

Plain sqlite3 (standard library) keeps the dependency list short and the SQL visible.
"""
import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "pethealth.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS pets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    species     TEXT NOT NULL DEFAULT 'dog',
    notes       TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS medications (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id              INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    name                TEXT NOT NULL,
    strength            TEXT NOT NULL DEFAULT '',      -- e.g. "500 mg"
    pills_per_dose      REAL NOT NULL,                 -- fractions allowed: 0.5, 1.25
    times               TEXT NOT NULL,                 -- "07:00,19:00"
    stock               REAL NOT NULL DEFAULT 0,       -- pills left in the box
    needs_prescription  INTEGER NOT NULL DEFAULT 0,
    start_date          TEXT NOT NULL,                 -- ISO date
    end_date            TEXT,                          -- NULL = chronic treatment
    active              INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS doses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id   INTEGER NOT NULL REFERENCES medications(id) ON DELETE CASCADE,
    scheduled_for   TEXT NOT NULL,                     -- ISO datetime of the planned dose
    recorded_at     TEXT NOT NULL,                     -- ISO datetime when it was marked
    status          TEXT NOT NULL CHECK (status IN ('taken', 'spat_out', 'skipped')),
    pills_used      REAL NOT NULL,
    note            TEXT NOT NULL DEFAULT '',
    UNIQUE (medication_id, scheduled_for)
);

CREATE TABLE IF NOT EXISTS stock_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id   INTEGER NOT NULL REFERENCES medications(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN ('restock', 'correction')),
    pills           REAL NOT NULL,                     -- restock: pills added; correction: new count
    recorded_at     TEXT NOT NULL,
    note            TEXT NOT NULL DEFAULT ''
);
"""


def db_path() -> Path:
    return Path(os.environ.get("PETHEALTH_DB", DEFAULT_DB))


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
