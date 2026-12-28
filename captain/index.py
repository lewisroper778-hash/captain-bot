"""Finds memories in a database of any size without loading it. Every entry is filed under its owner, so a search can't even reach anyone else's.

Two ways in, both read straight from the file:
- words: each word of each memory, filed by owner. Rare words count for more.
- meaning: a 48-byte fingerprint for each memory, compared inside the database. Only the closest few hundred have their full meaning read and compared exactly.
"""
from __future__ import annotations

import math
import re
import sqlite3
from array import array
from dataclasses import dataclass

import numpy as np

FACT, EPISODE, JOKE, EVENT, OLD = range(5)          # OLD is a fact that has stopped being true
VIEW, PLAN = 5, 6                                   # kept in tables of their own, and never filed here, so that an older version isn't confused by them
SHORTLIST = 240                                     # how many fingerprint matches get compared exactly
COMMON = 4000                                       # a word in more memories than this says nothing about which one is meant
DULL = frozenset(
    "the and his her their that with for has have likes uses about what this from they them are was you your does did dave why how when where who won can my is it to of on in at an and but not got get had "
    "again been just its me him she he we our us be do so if or as by up out off all any some more than then there here now one were will would could should im ive id theyre thats whats been being also "
    "which much many still ever never always today tonight yesterday too very really going go goes went said says say tell told know think want wants like mate yeah yes no ok okay well good".split())


def words(text: str) -> set[str]:
    """The words that carry the meaning, cut to six letters so that 'landing' finds 'landed'."""
    found = re.findall(r"[a-z][a-z0-9]+|\d+[a-z0-9]*", text.lower().replace("'", "").replace("’", ""))
    return {w[:6] if w.isalpha() else w for w in found if w not in DULL}


def pack(vector) -> bytes:
    """Scaled to one byte a number, which loses about 1% and takes a quarter of the space."""
    return array("b", (max(-127, min(127, round(v * 127 * 2.5))) for v in vector)).tobytes()


def unpack(blob: bytes) -> array:
    return array("b", blob)


def cosine(a, b) -> float:
    if len(a) != len(b):
        return 0.0
    top = sum(x * y for x, y in zip(a, b))
    return top / (math.sqrt(sum(x * x for x in a) * sum(y * y for y in b)) or 1.0)


def likeness(vector, blobs) -> list[float]:
    """How close each of these packed meanings is to `vector`. For tables small enough to compare in full, which at a few microseconds each is anything under a hundred thousand."""
    out = [0.0] * len(blobs)
    known = [i for i, blob in enumerate(blobs) if vector and blob and len(blob) == len(vector)]
    if known:
        table = np.frombuffer(b"".join(blobs[i] for i in known), dtype=np.int8).reshape(len(known), len(vector)).astype(np.float32)
        asked = np.asarray(vector, dtype=np.float32)
        for i, score in zip(known, table @ asked / (np.linalg.norm(table, axis=1) * np.linalg.norm(asked) + 1e-9)):
            out[i] = max(0.0, float(score))
    return out


def fingerprint(vector) -> bytes:
    bits = 0
    for v in vector:
        bits = bits << 1 | (v > 0)
    return bits.to_bytes((len(vector) + 7) // 8, "big")


@dataclass(frozen=True)
class Hit:
    kind: int
    ident: int
    meaning: float          # 0 to 1, how alike the meanings are
    shared: float           # 0 to 1, how much of what was asked is there word for word
    rare: bool              # one of the shared words is unusual for this person


class Index:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self._asked, self._size = 0, 0
        db.create_function("apart", 1, self._apart)

    def _apart(self, bits: bytes) -> int:
        return (int.from_bytes(bits, "big") ^ self._asked).bit_count() if len(bits) == self._size else 9999

    @staticmethod
    def _key(kind: int, ident: int) -> int:
        return ident * 4 + (FACT if kind == OLD else kind)

    # Filing. The caller holds the lock and the transaction -------------------------
    def put(self, kind: int, ident: int, owners, scope: int, text: str) -> None:
        self.db.executemany("INSERT OR REPLACE INTO terms VALUES(?,?,?,?,?)", [(o, w, kind, ident, scope) for o in owners for w in words(text)])

    def mean(self, kind: int, ident: int, owners, scope: int, vector) -> None:
        bits = fingerprint(vector)
        self.db.executemany("INSERT OR REPLACE INTO prints VALUES(?,?,?,?,?)", [(o, kind, ident, scope, bits) for o in owners])
        self.db.execute("INSERT OR REPLACE INTO meanings VALUES(?,?)", (self._key(kind, ident), pack(vector)))

    def drop(self, kind: int, ident: int, owners, text: str) -> None:
        self.db.executemany("DELETE FROM terms WHERE owner=? AND term=? AND kind=? AND ident=?", [(o, w, kind, ident) for o in owners for w in words(text)])
        self.db.executemany("DELETE FROM prints WHERE owner=? AND kind=? AND ident=?", [(o, kind, ident) for o in owners])
        self.db.execute("DELETE FROM meanings WHERE id=?", (self._key(kind, ident),))

    def meaning_of(self, kind: int, ident: int) -> array | None:
        row = self.db.execute("SELECT vec FROM meanings WHERE id=?", (self._key(kind, ident),)).fetchone()
        return unpack(row[0]) if row else None

    # Finding -----------------------------------------------------------------------
    def search(self, owner: int, scopes: tuple[int, ...] | None, text: str, vector, kinds: tuple[int, ...]) -> list[Hit]:
        """Everything of this owner's that might be about the same thing, not yet in order. `scopes` None means anywhere, for the owner's own eyes."""
        some, where = ",".join(map(str, kinds)), "" if scopes is None else f" AND scope IN ({','.join(map(str, scopes))})"
        asked = words(text)
        weights: dict[str, float] = {}
        shared: dict[tuple[int, int], float] = {}
        rare: set[tuple[int, int]] = set()
        for word in asked:
            rows = self.db.execute(f"SELECT kind,ident FROM terms WHERE owner=? AND term=? AND kind IN ({some}){where} LIMIT {COMMON}", (owner, word)).fetchall()
            weights[word] = 1 / (1 + math.log1p(len(rows))) if rows else 0.5       # a word he's never heard says less about what is meant
            if len(rows) == COMMON:
                continue
            for row in rows:
                shared[row] = shared.get(row, 0) + weights[word]
                if len(rows) <= 3:
                    rare.add(row)
        total = sum(weights.values()) or 1.0
        picked = set(sorted(shared, key=shared.get, reverse=True)[:SHORTLIST])
        if vector:
            self._asked, self._size = int.from_bytes(fingerprint(vector), "big"), (len(vector) + 7) // 8
            picked |= set(self.db.execute(f"SELECT kind,ident FROM prints WHERE owner=? AND kind IN ({some}){where} ORDER BY apart(bits) LIMIT {SHORTLIST}", (owner,)))
        hits = []
        for kind, ident in picked:
            known = self.meaning_of(kind, ident) if vector else None
            hits.append(Hit(kind, ident, max(0.0, cosine(vector, known)) if known else 0.0, shared.get((kind, ident), 0) / total, (kind, ident) in rare))
        return hits
