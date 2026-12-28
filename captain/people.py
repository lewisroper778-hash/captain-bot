"""What each person has told Dave about themselves, kept by Discord ID so that a changed nickname doesn't matter."""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from pathlib import Path

from .database import upgrade

MOST = 30
LONGEST = 160
# Things that don't belong in a chat bot's memory, whoever says them.
PRIVATE = re.compile(r"password|passcode|\bpin\b|api.?key|token|bank|sort code|card number|passport|national insurance|\bnino\b|"
                     r"address is|postcode|phone number|\b\d{9,}\b|[\w.]+@[\w.]+\.\w+", re.I)


class People:
    def __init__(self, database: Path):
        upgrade(database)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(database, check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, created REAL, text TEXT);
            CREATE INDEX IF NOT EXISTS facts_person ON facts(person);
            CREATE TABLE IF NOT EXISTS memory_off(person INTEGER PRIMARY KEY);
        """)
        self.db.commit()

    def facts(self, person: int) -> list[tuple[int, str]]:
        with self.lock:
            return list(self.db.execute("SELECT id,text FROM facts WHERE person=? ORDER BY id", (person,)))

    def is_on(self, person: int) -> bool:
        with self.lock:
            return not self.db.execute("SELECT 1 FROM memory_off WHERE person=?", (person,)).fetchone()

    def switch(self, person: int, on: bool) -> None:
        with self.lock, self.db:
            if on:
                self.db.execute("DELETE FROM memory_off WHERE person=?", (person,))
            else:
                self.db.execute("INSERT OR IGNORE INTO memory_off VALUES(?)", (person,))

    # Running jokes that belong to one person, set by whoever runs the server and stoppable by that person.
    def signoff(self, person: int) -> str | None:
        with self.lock:
            row = self.db.execute("SELECT style FROM signoffs WHERE person=? AND stopped=0", (person,)).fetchone()
        return row[0] if row else None

    def set_signoff(self, person: int, style: str | None) -> bool:
        """False if this person has said they don't want one."""
        with self.lock, self.db:
            row = self.db.execute("SELECT stopped FROM signoffs WHERE person=?", (person,)).fetchone()
            if row and row[0]:
                return False
            if style is None:
                self.db.execute("DELETE FROM signoffs WHERE person=?", (person,))
            else:
                self.db.execute("INSERT INTO signoffs(person,style) VALUES(?,?) ON CONFLICT(person) DO UPDATE SET style=excluded.style", (person, style))
        return True

    def stop_signoff(self, person: int, stop: bool) -> None:
        with self.lock, self.db:
            if stop:
                self.db.execute("INSERT INTO signoffs(person,style,stopped) VALUES(?,'',1) ON CONFLICT(person) DO UPDATE SET stopped=1", (person,))
            else:
                self.db.execute("DELETE FROM signoffs WHERE person=? AND style=''", (person,))
                self.db.execute("UPDATE signoffs SET stopped=0 WHERE person=?", (person,))

    def remember(self, person: int, text: str) -> str:
        """Returns the fact as saved, or raises ValueError saying why not."""
        text = re.sub(r"\s+", " ", str(text or "")).strip(" .")[:LONGEST]
        if len(text) < 3:
            raise ValueError("there was nothing to remember")
        if not self.is_on(person):
            raise ValueError("this person has turned their memory off, so nothing was saved. They can turn it on with /memory on")
        if PRIVATE.search(text):
            raise ValueError("that looks private, so it wasn't saved")
        with self.lock, self.db:
            known = self.facts(person)
            if any(old.casefold() == text.casefold() for _, old in known):
                return ""
            if len(known) >= MOST:
                self.db.execute("DELETE FROM facts WHERE id=?", (known[0][0],))
            self.db.execute("INSERT INTO facts(person,created,text) VALUES(?,?,?)", (person, time.time(), text))
        return text

    def forget(self, person: int, about: str | None = None, ident: int | None = None) -> int:
        """Forget one thing, whatever matches `about`, or everything. Only ever this person's own."""
        with self.lock, self.db:
            if ident is not None:
                return self.db.execute("DELETE FROM facts WHERE person=? AND id=?", (person, ident)).rowcount
            if about is None:
                return self.db.execute("DELETE FROM facts WHERE person=?", (person,)).rowcount
            words = {w for w in re.findall(r"\w+", about.casefold()) if len(w) > 2 and w not in {"the", "that", "about", "what", "said", "his", "her", "they"}}
            gone = 0
            for number, text in self.facts(person):
                if words and len(words & set(re.findall(r"\w+", text.casefold()))) >= max(1, (len(words) + 1) // 2):
                    gone += self.db.execute("DELETE FROM facts WHERE id=?", (number,)).rowcount
            return gone
