"""Looks after the database when Dave is updated: copies it first, then adds what the new version needs. Never removes anything."""
from __future__ import annotations

import logging
import shutil
import sqlite3
import time
from pathlib import Path

log = logging.getLogger(__name__)
SPARE = 500_000_000             # always left free on the disk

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
    ("1.5.0-dev2", """
        ALTER TABLE facts ADD COLUMN key TEXT NOT NULL DEFAULT '';         -- the wording with capitals and punctuation taken out, to spot repeats
        ALTER TABLE facts ADD COLUMN merged INTEGER;                       -- the newer fact that says the same thing
        ALTER TABLE facts ADD COLUMN episode INTEGER;                      -- the conversation it came up in
        ALTER TABLE facts ADD COLUMN filed INTEGER NOT NULL DEFAULT 0;     -- 0 can't be found yet, 1 by its words, 2 by its meaning too
        ALTER TABLE episodes ADD COLUMN filed INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE jokes ADD COLUMN filed INTEGER NOT NULL DEFAULT 0;
        CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, guild INTEGER, place INTEGER, open INTEGER, created REAL, text TEXT, key TEXT,
                            weight INTEGER NOT NULL DEFAULT 2, episode INTEGER, filed INTEGER NOT NULL DEFAULT 0);      -- things people did, one row each time
        CREATE INDEX events_person ON events(person, key);
        CREATE INDEX facts_key ON facts(person, key);
        CREATE INDEX facts_slot ON facts(person, slot) WHERE ended IS NULL;
        CREATE INDEX facts_todo ON facts(id) WHERE filed<2;
        CREATE INDEX episodes_todo ON episodes(id) WHERE filed<2;
        CREATE INDEX jokes_todo ON jokes(id) WHERE filed<2;
        CREATE INDEX events_todo ON events(id) WHERE filed<2;
        CREATE INDEX facts_episode ON facts(episode) WHERE episode IS NOT NULL;
        CREATE INDEX events_episode ON events(episode) WHERE episode IS NOT NULL;
        CREATE INDEX episode_people_person ON episode_people(person, episode);
        CREATE INDEX joke_people_person ON joke_people(person, joke);
        CREATE TABLE terms(owner INTEGER, term TEXT, kind INTEGER, ident INTEGER, scope INTEGER, PRIMARY KEY(owner, term, kind, ident)) WITHOUT ROWID;
        CREATE TABLE prints(owner INTEGER, kind INTEGER, ident INTEGER, scope INTEGER, bits BLOB, PRIMARY KEY(owner, kind, ident)) WITHOUT ROWID;
        CREATE TABLE meanings(id INTEGER PRIMARY KEY, vec BLOB);
        CREATE TABLE style(person INTEGER PRIMARY KEY, said INTEGER NOT NULL DEFAULT 0, words INTEGER NOT NULL DEFAULT 0, swore INTEGER NOT NULL DEFAULT 0,
                           laughed INTEGER NOT NULL DEFAULT 0);             -- how somebody talks, as counts only
        CREATE TABLE brought_up(kind INTEGER, ident INTEGER, at REAL, PRIMARY KEY(kind, ident)) WITHOUT ROWID;
        CREATE TABLE public_replies(message INTEGER PRIMARY KEY);          -- Dave's own messages that were written with no memories in front of him
        CREATE TABLE progress(name TEXT PRIMARY KEY, value INTEGER);
        UPDATE manners SET cloud=0;                                        -- memories never go online now, whatever anyone chose before
        UPDATE facts SET vector=NULL;                                      -- meanings are kept in a smaller form from here on
        UPDATE episodes SET vector=NULL;
        UPDATE jokes SET vector=NULL;
    """),
    ("2.0.0", """
        ALTER TABLE facts ADD COLUMN sure REAL NOT NULL DEFAULT 0.75;      -- how certain he is, 0 to 1
        ALTER TABLE facts ADD COLUMN until REAL;                           -- when something temporary stops being true
        ALTER TABLE events ADD COLUMN because TEXT NOT NULL DEFAULT '';    -- why it happened, in their words
        CREATE INDEX facts_until ON facts(until) WHERE until IS NOT NULL AND ended IS NULL;
        CREATE TABLE timings(day TEXT, kind TEXT, count INTEGER, ms INTEGER, worst INTEGER, PRIMARY KEY(day, kind)) WITHOUT ROWID;   -- how long answers took, nothing about what was asked
        CREATE TABLE exams(id INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT, size TEXT, started REAL, finished REAL, models TEXT);
        CREATE TABLE exam_answers(exam INTEGER, question TEXT, category TEXT, passed INTEGER, ms INTEGER, answer TEXT, why TEXT, PRIMARY KEY(exam, question)) WITHOUT ROWID;
    """),
    ("2.0.0-dev2", """
        ALTER TABLE facts ADD COLUMN guild INTEGER NOT NULL DEFAULT 0;     -- the server it was said on, so that it stays there. 0 until that's worked out, -1 if it can't be
        UPDATE facts SET guild=COALESCE((SELECT guild FROM episodes e WHERE e.id=facts.episode), (SELECT guild FROM events v WHERE v.place=facts.place AND facts.place<>0 LIMIT 1),
                                        (SELECT guild FROM episodes e WHERE e.place=facts.place AND facts.place<>0 LIMIT 1), 0);
        CREATE TABLE allowance(day TEXT, what TEXT, used INTEGER, PRIMARY KEY(day, what)) WITHOUT ROWID;       -- requests used today, so that a restart doesn't lose count
        CREATE INDEX facts_guild ON facts(guild) WHERE guild<=0;
        UPDATE terms SET scope=-(SELECT guild FROM facts f WHERE f.id=ident) WHERE kind IN (0,4) AND scope=0 AND (SELECT guild FROM facts f WHERE f.id=ident)>0;
        UPDATE prints SET scope=-(SELECT guild FROM facts f WHERE f.id=ident) WHERE kind IN (0,4) AND scope=0 AND (SELECT guild FROM facts f WHERE f.id=ident)>0;
    """),
    ("2.1.0", """
        CREATE TABLE routes(message INTEGER PRIMARY KEY, place INTEGER, created REAL, went TEXT, why TEXT, model TEXT, fallback TEXT, retried TEXT, seconds REAL, total REAL, requests INTEGER, searches INTEGER NOT NULL DEFAULT 0,
                            about INTEGER NOT NULL DEFAULT 0, part INTEGER NOT NULL DEFAULT 0);      -- who wrote each of his messages and what it took. Nothing about who asked, or what was said
        CREATE INDEX routes_place ON routes(place, message);
        CREATE INDEX routes_created ON routes(created);
    """),
    # Nothing here changes a table that 2.1.0 writes to without naming its columns, so going back to it needs no restore.
    ("2.2.0", """
        CREATE TABLE plans(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, guild INTEGER, place INTEGER, open INTEGER, created REAL, text TEXT, key TEXT, starts REAL, ends REAL,
                           told INTEGER NOT NULL DEFAULT 0, vec BLOB);     -- what somebody has coming up. told: 1 mentioned before it, 2 asked how it went, 4 called off
        CREATE INDEX plans_person ON plans(person, ends);
        CREATE TABLE views(id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, place INTEGER, open INTEGER, created REAL, topic TEXT, key TEXT, text TEXT, vec BLOB);     -- what Dave has said he thinks of something, so that he sticks to it
        CREATE INDEX views_guild ON views(guild, key);
        CREATE TABLE rested(kind INTEGER, ident INTEGER, times INTEGER NOT NULL DEFAULT 0, until REAL NOT NULL DEFAULT 0, PRIMARY KEY(kind, ident)) WITHOUT ROWID;    -- how often he has used a memory, and how long to leave it alone
        CREATE TABLE landed(person INTEGER, kind TEXT, tried INTEGER NOT NULL DEFAULT 0, hit INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(person, kind)) WITHOUT ROWID;    -- which sort of joke makes somebody laugh, as counts only
        CREATE TABLE last_seen(person INTEGER, guild INTEGER, at REAL, PRIMARY KEY(person, guild)) WITHOUT ROWID;
        ALTER TABLE episodes ADD COLUMN outcome TEXT NOT NULL DEFAULT '';  -- how something left unfinished turned out
        CREATE TRIGGER forget_the_rest AFTER DELETE ON style BEGIN         -- "forget everything" clears `style`, in every version, so it clears these too even if an older one is running
            DELETE FROM plans WHERE person=OLD.person;
            DELETE FROM landed WHERE person=OLD.person;
            DELETE FROM last_seen WHERE person=OLD.person;
        END;
    """),
    # The first test build let something said in a private channel change a memory that was open to everyone. It never went live, and what it wrote can't be told apart, so that goes.
    ("2.2.0-dev2", """
        CREATE TABLE asides(kind INTEGER, ident INTEGER, place INTEGER, created REAL, text TEXT NOT NULL DEFAULT '', PRIMARY KEY(kind, ident, place)) WITHOUT ROWID;
                                                                           -- a memory from the open that has since changed, but only in what was said in one private channel. The memory itself is left as it was
        ALTER TABLE plans ADD COLUMN rough INTEGER NOT NULL DEFAULT 0;     -- "in about a month" and not a day they named
        UPDATE episodes SET outcome='';
        DELETE FROM plans;
        CREATE TRIGGER facts_asides AFTER DELETE ON facts BEGIN DELETE FROM asides WHERE kind=0 AND ident=OLD.id; END;
        CREATE TRIGGER episodes_asides AFTER DELETE ON episodes BEGIN DELETE FROM asides WHERE kind=1 AND ident=OLD.id; END;
        CREATE TRIGGER plans_asides AFTER DELETE ON plans BEGIN DELETE FROM asides WHERE kind=6 AND ident=OLD.id; END;
    """),
    ("2.2.1", """
        CREATE TABLE channels(place INTEGER PRIMARY KEY, guild INTEGER NOT NULL DEFAULT 0, level TEXT NOT NULL, sensitivity TEXT NOT NULL, cooldown INTEGER NOT NULL, changed REAL);       -- how much he joins in, where somebody has chosen
        ALTER TABLE manners ADD COLUMN called_only INTEGER NOT NULL DEFAULT 0;     -- they'd rather he waited to be called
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


def room(database: Path) -> tuple[int, int]:
    """(bytes used by the memory file, bytes free on that disk)."""
    used = sum(f.stat().st_size for f in database.parent.glob(database.name + "*") if f.is_file())
    return used, shutil.disk_usage(database.parent).free


def nightly(database: Path, keep: int = 7) -> Path | None:
    """Tonight's backup, keeping the last week of them. Copies made before an upgrade are never cleared out.

    If the disk is nearly full it makes room by dropping its own oldest nightly copies, always leaving one, and never touches the memory itself."""
    target = database.parent / "backups" / f"captain-{time.strftime('%Y-%m-%d')}.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = sorted(target.parent.glob("captain-20??-??-??.db"))
    used, free = room(database)
    while free < used + SPARE and len(kept) > 1:
        kept.pop(0).unlink(missing_ok=True)
        free = room(database)[1]
    if free < used + SPARE:
        log.warning("Not enough free space for tonight's backup (%.1f GB free)", free / 1e9)
        return None
    db = sqlite3.connect(database)
    try:
        copy(db, target)
        db.execute("PRAGMA optimize")
    finally:
        db.close()
    for old in sorted(target.parent.glob("captain-20??-??-??.db"))[:-keep]:
        old.unlink(missing_ok=True)
    return target
