"""Looks after the database when Dave is updated: copies it first, then adds what the new version needs. Never removes anything."""
from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

log = logging.getLogger(__name__)

# One entry per step, in order. Add to the end, and never change one that has been released.
STEPS: tuple[tuple[str, str], ...] = (
    ("1.5.0", """
        CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, created REAL, text TEXT);
        CREATE INDEX IF NOT EXISTS facts_person ON facts(person);
        CREATE TABLE IF NOT EXISTS memory_off(person INTEGER PRIMARY KEY);
        ALTER TABLE facts ADD COLUMN slot TEXT NOT NULL DEFAULT '';        -- what it's about, for facts that replace each other
        ALTER TABLE facts ADD COLUMN weight INTEGER NOT NULL DEFAULT 3;    -- 1 passing remark, 5 important
        ALTER TABLE facts ADD COLUMN seen INTEGER NOT NULL DEFAULT 1;      -- how often it has come up
        ALTER TABLE facts ADD COLUMN place INTEGER NOT NULL DEFAULT 0;     -- the channel it was said in
        ALTER TABLE facts ADD COLUMN open INTEGER NOT NULL DEFAULT 1;      -- 0 if that channel is private
        ALTER TABLE facts ADD COLUMN ended REAL;                           -- when it stopped being true
        ALTER TABLE facts ADD COLUMN vector BLOB;                          -- its meaning, for recall
        CREATE TABLE signoffs(person INTEGER PRIMARY KEY, style TEXT NOT NULL, stopped INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE manners(person INTEGER PRIMARY KEY, told INTEGER NOT NULL DEFAULT 0, cloud INTEGER NOT NULL DEFAULT 0, hinted REAL NOT NULL DEFAULT 0,
                             banter INTEGER NOT NULL DEFAULT 1, clean INTEGER NOT NULL DEFAULT 0, length TEXT NOT NULL DEFAULT '');
        CREATE TABLE episodes(id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, place INTEGER, open INTEGER, created REAL, summary TEXT,
                              unfinished TEXT NOT NULL DEFAULT '', asked INTEGER NOT NULL DEFAULT 0, vector BLOB);
        CREATE TABLE episode_people(episode INTEGER, person INTEGER, PRIMARY KEY(episode, person));
        CREATE TABLE jokes(id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, place INTEGER, open INTEGER, created REAL, text TEXT, vector BLOB);
        CREATE TABLE joke_people(joke INTEGER, person INTEGER, PRIMARY KEY(joke, person));
        CREATE TABLE due(place INTEGER PRIMARY KEY, guild INTEGER, open INTEGER, after INTEGER, at REAL);
        CREATE TABLE linked(fact INTEGER, person INTEGER, PRIMARY KEY(fact, person));      -- a fact that names somebody else, who may see and delete it
        CREATE TABLE corrections(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, author TEXT, created REAL, text TEXT);
    """),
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
            try:
                db.executescript(f"BEGIN;\n{script}\nPRAGMA user_version={number};\nCOMMIT;")
            except sqlite3.Error:
                if db.in_transaction:
                    db.rollback()               # leave the old database exactly as it was
                raise
            log.info("Database ready for version %s", version)
    finally:
        db.close()


def copy(db: sqlite3.Connection, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    other = sqlite3.connect(target)
    try:
        db.backup(other)
    finally:
        other.close()
    log.info("Database copied to %s", target.name)


def nightly(database: Path, keep: int = 7) -> Path:
    """Tonight's backup, keeping the last week of them. Copies made before an upgrade are never cleared out."""
    target = database.parent / "backups" / f"captain-{time.strftime('%Y-%m-%d')}.db"
    db = sqlite3.connect(database)
    try:
        copy(db, target)
        db.execute("PRAGMA optimize")
    finally:
        db.close()
    for old in sorted(target.parent.glob("captain-20??-??-??.db"))[:-keep]:
        old.unlink(missing_ok=True)
    return target
