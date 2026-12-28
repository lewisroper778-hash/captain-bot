"""Looks after the database when Dave is updated: copies it first, then adds what the new version needs. Never removes anything."""
from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

log = logging.getLogger(__name__)

# One entry per step, in order. Add to the end, and never change an old one.
STEPS: tuple[tuple[str, str], ...] = (
    ("1.5.0", "CREATE TABLE IF NOT EXISTS signoffs(person INTEGER PRIMARY KEY, style TEXT NOT NULL, stopped INTEGER NOT NULL DEFAULT 0);"),
)


def upgrade(database: Path) -> None:
    fresh = not database.exists()
    database.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(database)
    try:
        at = db.execute("PRAGMA user_version").fetchone()[0]
        if at > len(STEPS):
            log.warning("The database is from a newer version of Dave. Carrying on, since nothing is ever removed.")
            return
        if at == len(STEPS):
            return
        if not fresh:
            copy(db, database.parent / "backups" / f"captain-before-{STEPS[-1][0]}-{time.strftime('%Y%m%d-%H%M%S')}.db")
        for number, (version, script) in enumerate(STEPS[at:], at + 1):
            db.executescript(f"BEGIN;\n{script}\nPRAGMA user_version={number};\nCOMMIT;")
            log.info("Database ready for version %s", version)
    finally:
        db.close()


def copy(db: sqlite3.Connection, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as other:
        db.backup(other)
    other.close()
    log.info("Database copied to %s", target.name)
