"""The captain's bookshelf: your manuals and your own notes, searchable by page."""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

SUFFIXES = {".pdf", ".txt", ".md"}
CHUNK = 1100
OVERLAP = 150
MAX_PAGES = 6000
STOP = set("""a about after all also am an and any are as at be because been before but by can cant could did do does doing dont
for from get gets getting give go goes going got had has have he hello help her hey hi him his how i if im in into is isnt it its just
know let like me mean my need no not of off ok on one or our out please pls same she should show so some tell than thanks that the their them
then there they this to too up us use want was we were what whats when where which who why will with wont would yes you your
captain cap skipper mate dave""".split())


@dataclass(frozen=True)
class Passage:
    title: str
    page: int
    text: str
    kind: str        # "manual" or "note"

    @property
    def source(self) -> str:
        if self.kind == "note":
            return self.title
        return f"{self.title}, p.{self.page}" if self.page else self.title


def terms(query: str) -> list[str]:
    seen: dict[str, None] = {}
    for word in re.findall(r"[a-z0-9]+", query.lower().replace("'", "")):
        if len(word) > 1 and word not in STOP:
            seen[word] = None
    return list(seen)[:16]


def split(text: str) -> list[str]:
    text = re.sub(r"[ \t\u00a0]+", " ", text.replace("\x00", ""))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    parts = []
    start = 0
    while start < len(text):
        end = min(len(text), start + CHUNK)
        if end < len(text):
            cut = max(text.rfind("\n", start + CHUNK // 2, end), text.rfind(". ", start + CHUNK // 2, end))
            if cut > 0:
                end = cut + 1
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= len(text):
            break
        start = end - OVERLAP
    return parts


def read_pages(path: Path):
    """Yield (page number, text). Page 0 means the file has no pages."""
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("it is password protected")
        for number, page in enumerate(reader.pages, 1):
            if number > MAX_PAGES:
                break
            try:
                yield number, page.extract_text() or ""
            except Exception:                       # one broken page shouldn't lose the manual
                log.info("Skipped unreadable page %s of %s", number, path.name)
    else:
        yield 0, path.read_text(encoding="utf-8", errors="replace")


class Library:
    def __init__(self, database: Path, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.index_lock = threading.Lock()
        self.db = sqlite3.connect(database, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS manuals(id INTEGER PRIMARY KEY, file TEXT UNIQUE, size INTEGER, changed REAL,
                                               pages INTEGER, chunks INTEGER, problem TEXT);
            CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT, author TEXT, created REAL, text TEXT);
            CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(text, title, kind UNINDEXED, ref UNINDEXED, page UNINDEXED,
                                                                   tokenize='porter unicode61');
        """)
        self.db.commit()

    # Manuals -----------------------------------------------------------------
    def sync(self) -> list[str]:
        """Index new or changed files and forget deleted ones. Returns what happened, in plain words."""
        report = []
        with self.index_lock:
            present = {p.name: p for p in sorted(self.folder.iterdir())
                       if p.is_file() and p.suffix.lower() in SUFFIXES and not p.name.startswith(".")}
            with self.lock:
                known = {row[0]: row[1:] for row in self.db.execute("SELECT file,size,changed,id FROM manuals")}
            for name, (_, _, ident) in known.items():
                if name not in present:
                    self._forget(ident)
                    report.append(f"Removed {name}")
            for name, path in present.items():
                stat = path.stat()
                if name in known and known[name][0] == stat.st_size and abs(known[name][1] - stat.st_mtime) < 1:
                    continue
                if time.time() - stat.st_mtime < 5 and name not in known:
                    time.sleep(1)                   # may still be copying in over the network
                    if path.stat().st_size != stat.st_size:
                        continue
                if name in known:
                    self._forget(known[name][2])
                report.append(self._index(path, stat.st_size, stat.st_mtime))
        return report

    def _forget(self, ident: int) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM passages WHERE kind='manual' AND ref=?", (ident,))
            self.db.execute("DELETE FROM manuals WHERE id=?", (ident,))

    def _index(self, path: Path, size: int, changed: float) -> str:
        rows, pages, problem = [], 0, ""
        try:
            for number, text in read_pages(path):
                pages += 1
                rows += [(piece, path.stem, number) for piece in split(text)]
        except Exception as error:
            log.warning("Could not read %s: %s", path.name, error)
            problem = str(error)[:120] if isinstance(error, ValueError) else "the file is damaged or not a real PDF"
            rows = []
        if not rows and not problem:
            problem = "it has no readable text (it is probably a scan)"
        with self.lock, self.db:
            cursor = self.db.execute("INSERT INTO manuals(file,size,changed,pages,chunks,problem) VALUES(?,?,?,?,?,?)",
                                     (path.name, size, changed, pages, len(rows), problem))
            self.db.executemany("INSERT INTO passages(text,title,kind,ref,page) VALUES(?,?,'manual',?,?)",
                                [(text, title, cursor.lastrowid, page) for text, title, page in rows])
        if problem:
            return f"Couldn't use {path.name}: {problem}"
        return f"Added {path.name} ({pages} page{'s' if pages != 1 else ''})"

    def manuals(self) -> list[tuple[str, int, str]]:
        with self.lock:
            return list(self.db.execute("SELECT file,pages,problem FROM manuals ORDER BY file COLLATE NOCASE"))

    def remove_manual(self, name: str) -> bool:
        if name not in {row[0] for row in self.manuals()}:
            return False
        (self.folder / name).unlink(missing_ok=True)
        self.sync()
        return True

    # Notes -------------------------------------------------------------------
    def add_note(self, text: str, author: str) -> int:
        with self.lock, self.db:
            ident = self.db.execute("INSERT INTO notes(author,created,text) VALUES(?,?,?)",
                                    (author, time.time(), text)).lastrowid
            self.db.execute("INSERT INTO passages(text,title,kind,ref,page) VALUES(?,?,'note',?,0)",
                            (text, f"Note {ident}", ident))
        return ident

    def notes(self) -> list[tuple[int, str, str]]:
        with self.lock:
            return list(self.db.execute("SELECT id,author,text FROM notes ORDER BY id DESC"))

    def remove_note(self, ident: int) -> bool:
        with self.lock, self.db:
            self.db.execute("DELETE FROM passages WHERE kind='note' AND ref=?", (ident,))
            return self.db.execute("DELETE FROM notes WHERE id=?", (ident,)).rowcount > 0

    # Search ------------------------------------------------------------------
    def search(self, query: str, limit: int = 4, strict: bool = False) -> list[Passage]:
        """Best passages first. `strict` drops weak matches, for searches nobody asked for."""
        words = terms(query)
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)
        with self.lock:
            rows = list(self.db.execute(
                "SELECT text,title,kind,page,bm25(passages,1.0,2.5) AS score FROM passages WHERE passages MATCH ? "
                "ORDER BY score LIMIT 40", (match,)))
        found = []
        need = 1 if len(words) == 1 else 2
        for text, title, kind, page, score in rows:
            have = set(terms_all(f"{title} {text}"))
            hits = sum(any(h.startswith(w[:max(4, len(w) - 2)]) for h in have) if len(w) > 4 else w in have for w in words)
            if strict and hits < need:
                continue
            found.append((-hits, 0 if kind == "note" else 1, score, Passage(title, page, text, kind)))
        found.sort(key=lambda item: item[:3])
        return [item[3] for item in found[:limit]]


def terms_all(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())
