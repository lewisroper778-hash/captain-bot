"""Public pages he has already read, kept on the home server so that he can use them again, know how old they are, and refresh them.

Only public pages and what they said. Who asked and what they asked are never kept: a search is stored as a fingerprint that can't be turned back into words.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

from .verify import SENTENCE, _content, _figures, _near

DAY = 86400
LASTS = {"official": 45 * DAY, "": 14 * DAY, "forum": 14 * DAY}       # how long before a page is worth reading again
NEWS = DAY / 4
KEEP = 60_000_000                                                     # bytes of page text. Public pages can be fetched again, so unlike memories these have a limit


def _print(query: str, recent: bool) -> str:
    plain = " ".join(sorted(set(re.findall(r"[a-z0-9]+", query.lower()))))
    return hashlib.sha256(f"{plain}|{recent}".encode()).hexdigest()[:32]


class Knowledge:
    def __init__(self, database: Path):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(database, check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE, title TEXT, text TEXT, published TEXT, fetched REAL, standing TEXT, changed INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS lookups(mark TEXT PRIMARY KEY, urls TEXT, fetched REAL, lasts REAL);
            CREATE VIRTUAL TABLE IF NOT EXISTS page_words USING fts5(title, text, content='pages', content_rowid='id', tokenize='porter unicode61');
        """)
        self.db.commit()

    def save(self, query: str, recent: bool, results: list[tuple[str, str, str, str]], standing, now: float | None = None) -> None:
        now = now or time.time()
        with self.lock, self.db:
            for title, url, text, published in results:
                old = self.db.execute("SELECT id,title,text FROM pages WHERE url=?", (url,)).fetchone()
                if old:
                    self.db.execute("INSERT INTO page_words(page_words,rowid,title,text) VALUES('delete',?,?,?)", old)
                    self.db.execute("UPDATE pages SET title=?,text=?,published=?,fetched=?,changed=changed+? WHERE id=?", (title, text, published, now, int(old[2] != text), old[0]))
                    ident = old[0]
                else:
                    ident = self.db.execute("INSERT INTO pages(url,title,text,published,fetched,standing) VALUES(?,?,?,?,?,?)", (url, title, text, published, now, standing(url))).lastrowid
                self.db.execute("INSERT INTO page_words(rowid,title,text) VALUES(?,?,?)", (ident, title, text))
            lasts = NEWS if recent else min([LASTS.get(standing(r[1]), 14 * DAY) for r in results] or [DAY])
            self.db.execute("INSERT OR REPLACE INTO lookups VALUES(?,?,?,?)", (_print(query, recent), json.dumps([r[1] for r in results]), now, lasts))

    def recall(self, query: str, recent: bool = False, stale: bool = False, now: float | None = None) -> tuple[list[tuple[str, str, str, str]], float]:
        """(results, age in seconds) of the same search done before. Only while it's still fresh, unless `stale` says that something old is better than nothing."""
        now = now or time.time()
        with self.lock:
            row = self.db.execute("SELECT urls,fetched,lasts FROM lookups WHERE mark=?", (_print(query, recent),)).fetchone()
            if not row or not stale and now - row[1] > row[2]:
                return [], 0
            found = [self.db.execute("SELECT title,url,text,published FROM pages WHERE url=?", (url,)).fetchone() for url in json.loads(row[0])]
        return [tuple(f) for f in found if f], now - row[1]

    def search(self, query: str, limit: int = 3, now: float | None = None) -> list[tuple[str, str, str, str, float]]:
        """Pages he has read before on the same subject, whatever was searched for at the time. Needs most of the words, so it doesn't offer something merely similar."""
        words = [w for w in dict.fromkeys(re.findall(r"[a-z0-9]{3,}", query.lower())) if w not in ("the", "and", "for", "what", "how", "why", "does", "with", "are", "you")][:12]
        if len(words) < 2:
            return []
        now = now or time.time()
        with self.lock:
            rows = self.db.execute("SELECT p.title,p.url,p.text,p.published,p.fetched FROM page_words w JOIN pages p ON p.id=w.rowid WHERE page_words MATCH ? ORDER BY bm25(page_words,3.0,1.0) LIMIT 20",
                                   (" OR ".join(f'"{w}"' for w in words),)).fetchall()
        good = [(t, u, x, d, now - f) for t, u, x, d, f in rows if sum(w[:6] in f"{t} {x}".lower() for w in words) >= max(2, 0.7 * len(words))]
        return good[:limit]

    def tidy(self) -> int:
        """Makes room by dropping the pages read longest ago."""
        gone = 0
        with self.lock, self.db:
            size = self.db.execute("SELECT COALESCE(sum(length(text)),0) FROM pages").fetchone()[0]
            for ident, title, text in self.db.execute("SELECT id,title,text FROM pages ORDER BY fetched").fetchall() if size > KEEP else ():
                self.db.execute("INSERT INTO page_words(page_words,rowid,title,text) VALUES('delete',?,?,?)", (ident, title, text))
                self.db.execute("DELETE FROM pages WHERE id=?", (ident,))
                size, gone = size - len(text), gone + 1
                if size <= KEEP * 0.9:
                    break
            self.db.execute("DELETE FROM lookups WHERE fetched<?", (time.time() - 365 * DAY,))
        return gone

    def count(self) -> tuple[int, int]:
        """(pages kept, how many are due a refresh)."""
        with self.lock:
            rows = self.db.execute("SELECT standing,fetched FROM pages").fetchall()
        return len(rows), sum(time.time() - fetched > LASTS.get(standing, 14 * DAY) for standing, fetched in rows)


def disagreements(pages: list[tuple[str, str, str, str]], most: int = 3) -> list[str]:
    """Where two pages give different figures for what is clearly the same thing."""
    seen, found = [], []
    for tag, _, text, published in pages:
        for sentence in SENTENCE.split(text):
            figures, about = _figures(sentence), _content(sentence)
            if len(figures) != 1 or len(about) < 3:
                continue
            written, kind, size = figures[0]
            for other_tag, other, other_kind, other_size, other_written, other_date in seen:
                shared = about & other
                if tag != other_tag and kind == other_kind and not _near(size, other_size) and len(shared) >= 3 and len(shared) >= 0.6 * min(len(about), len(other)):
                    dates = f" ({other_date[:10] or 'undated'} against {published[:10] or 'undated'})" if other_date or published else ""
                    found.append(f"{other_tag} says {other_written} and {tag} says {written} about {', '.join(sorted(shared)[:3])}{dates}")
                    break
            seen.append((tag, about, kind, size, written, published))
    return list(dict.fromkeys(found))[:most]


def headline_only(title: str, text: str) -> bool:
    """Whether a headline promises something that the text underneath never mentions."""
    promised = _content(re.split(r" [-|–] ", title)[0])
    return len(promised) >= 4 and len(text) > 200 and len(promised & _content(text)) <= 0.25 * len(promised)
