"""What Dave remembers about people, conversations and in-jokes. It all stays in one file on the home server.

Everything is kept by Discord ID, so a changed nickname doesn't matter and nobody can be mistaken for anyone else.
Something said in a private channel is only ever used in that channel.

There is no limit on how much he remembers, and nothing is dropped for being old. A fact that stops being true is archived, not deleted.
"""
from __future__ import annotations

import random
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .character import about_dave
from .family import false_about_him, slips
from .database import room, upgrade
from .index import EPISODE, EVENT, FACT, JOKE, OLD, PLAN, Index, cosine, likeness, pack, words

LONGEST = 160
TIDY_AT_ONCE = 500              # new facts checked for repeats each night
# Never kept, whoever asks.
SECRET = re.compile(r"password|passcode|\bpin\b(?! number of)|api.?key|\btoken\b|bank|sort code|card number|passport|national insurance|\bnino\b|driving licen[cs]e number|"
                    r"address is|postcode|phone number|\b\d{9,}\b|[\w.]+@[\w.]+\.\w+|(?-i:\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b)", re.I)
# Kept only when that person asks for it in so many words.
SENSITIVE = re.compile(
    r"\b(?:gay|lesbian|bi(?:sexual)?|trans(?:gender)?|queer|straight|sexuality|sex(?:ual)?|came out|pregnan\w*|miscarr\w*|abortion|"
    r"depress\w*|anxi(?:ety|ous)|autis\w*|adhd|bipolar|ptsd|therap(?:y|ist)|counsell\w*|medicat\w*|antidepressant\w*|diagnos\w*|cancer|diabet\w*|epilep\w*|hiv|disab\w*|illness|"
    r"disease|surgery|hospital|doctor|suicid\w*|self.harm\w*|eating disorder|anorexi\w*|alcoholic|addict\w*|rehab|drugs?|cocaine|weed|cannabis|"
    r"christian|catholic|muslim|islam|jewish|hindu|sikh|buddhist|atheist|religio\w*|church|mosque|vot(?:e|es|ed|ing) (?:for )?\w+|labour|tory|tories|conservative party|reform uk|lib dem\w*|politic\w*|"
    r"salary|wage\w*|earns?|debt\w*|loan|mortgage|bankrupt\w*|benefits|universal credit|redundan\w*|sacked|"
    r"arrest\w*|convict\w*|prison|court case|police|abus\w*|assault\w*|rape\w*|immigra\w*|visa|asylum|divorc\w*|affair|cheat(?:ed|ing) on|split up|broke up|died|death|funeral|passed away|"
    r"lives? (?:in|at|on|near)|school|sixth form|\d+ years old|aged? \d+)\b", re.I)

# Facts of these kinds replace each other. The first group can only have one answer at a time.
ONE = {
    "name": r"(?:likes|wants|prefers) to be called|goes by|known as",
    "home airport": r"home (?:airport|base|field)|based (?:at|out of)|local airport",
    "graphics card": r"\b(?:rtx|gtx|radeon|rx) ?\d{3,4}|graphics card|\bgpu\b",
    "processor": r"\b(?:ryzen|i[3579]-?\d{4,5}|threadripper|core ultra)|\bcpu\b|processor",
    "memory": r"\b\d+ ?gb (?:of )?(?:ram|memory|ddr)",
    "main aircraft": r"\b(?:main(?:ly)?|mostly|usually|only|favou?rite) (?:\w+ ){0,2}(?:fl(?:y|ies)|aircraft|plane)|fl(?:y|ies) (?:mainly|mostly)|favou?rite (?:aircraft|plane)",
}
# These can have several, and only a word like "now" or "switched" means the old one is over.
MANY = {
    "aircraft": r"\bfl(?:y|ies|ying)\b",
    "sim": r"\b(?:msfs|microsoft flight sim\w*|x-?plane|p3d|prepar3d|fsx|dcs)\b",
    "working on": r"\b(?:working on|building|learning|training for|studying)\b",
}
SOMEONE_ELSE = re.compile(r"[A-Z][\w-]+(?:'s)?\s|(?:he|she|they|\w+ (?:is|has|was) their)\b|their (?:\w+ )?(?:brother|sister|husband|wife|boyfriend|girlfriend|partner|cousin|mate|friend|flatmate|housemate|boss|"
                          r"son|daughter|kid|child|dad|mum|father|mother|uncle|aunt|nephew|niece|grandad|nan|ex|colleague|neighbour)s?\b")
CHANGED = re.compile(r"\b(?:now|switched|moved (?:on )?to|instead|no longer|not .{0,20}any ?more|these days|changed|gone over to|swapped|upgraded|replaced|new)\b", re.I)
ALSO = re.compile(r"\b(?:also|as well|too|another|both)\b", re.I)


# What sort of joke it was: (when it goes down well, when it doesn't).
JOKES = {
    "callback": ("laughs most when you bring up things they've done", "doesn't laugh much at having old stories brought up"),
    "comeback": ("loves a good comeback", "doesn't enjoy being wound up, so go easy"),
    "story": ("laughs most at your stories about home", "isn't fussed about your stories from home"),
    "quip": ("likes it dry and quick", "doesn't laugh much at quick one-liners"),
}


class NotSaved(ValueError):
    """The message says why, for the person."""


@dataclass(frozen=True)
class Fact:
    id: int
    text: str
    open: bool
    slot: str = ""
    place: int = 0
    when: float = 0


@dataclass(frozen=True)
class Episode:
    id: int
    when: float
    summary: str
    unfinished: str = ""


@dataclass
class Memory:
    """Something that came to mind, ready to be put in front of the home model."""
    kind: int
    id: int
    text: str
    when: float
    score: float
    meaning: float = 0
    sure: float = 1             # how certain he is of it
    because: str = ""
    times: int = 1              # on how many different days something like this has happened
    unfinished: str = ""
    ends: float = 0             # for something that hasn't happened yet, the end of its last day
    outcome: str = ""           # how something left unfinished turned out
    rough: bool = False         # "in about a month", and not a day they named


@dataclass
class Manners:
    """How somebody likes to be spoken to."""
    told: bool = False
    hinted: float = 0
    banter: bool = True
    clean: bool = False
    length: str = ""
    called_only: bool = False


def _day_of(when: float) -> int:
    from .recall import day_of                              # it uses this module too
    return day_of(when)


def slot_of(text: str) -> str:
    for table in (ONE, MANY):
        for slot, pattern in table.items():
            if re.search(pattern, text, re.I):
                return slot
    return ""


def plain(text: str) -> str:
    return " ".join(w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in ("the", "a", "an"))


def telling(text: str) -> set[str]:
    """The parts that make two similar sentences different things: numbers, names, and whether it's a yes or a no."""
    no = {"no"} if re.search(r"\b(?:not|never|no|hates?|dislikes?|stopped|can't|\w+n't)\b", text, re.I) else set()
    return no | {w.casefold() for w in re.findall(r"\b(?:\w*\d\w*|(?-i:[A-Z])\w+)\b", text)}


class People:
    def __init__(self, database: Path):
        upgrade(database)
        self.path = database
        self.lock = threading.RLock()
        self.db = sqlite3.connect(database, check_same_thread=False)
        self.index = Index(self.db)
        self._file_waiting()

    def _one(self, sql: str, *values):
        with self.lock:
            return self.db.execute(sql, values).fetchone()

    def _all(self, sql: str, *values) -> list:
        with self.lock:
            return list(self.db.execute(sql, values))

    def _do(self, sql: str, *values) -> int:
        with self.lock, self.db:
            return self.db.execute(sql, values).rowcount

    # Filing, so that things can be found ------------------------------------------
    @staticmethod
    def _scope(open: bool, place: int, guild: int = 0) -> int:
        """0 is usable anywhere, -server anywhere on that server, +channel only in that channel."""
        return (-guild if open and guild else 0 if open else place) or (0 if open else 1)

    # Something said in the open may change anything that can be seen from there. Something said in a private channel may change only what belongs to that channel. When it's about a memory
    # from the open, that memory stays exactly as it was, and an "aside" notes that here, and only here, it's out of date.
    @staticmethod
    def _may_change(open: bool, place: int, its_open, its_place: int) -> bool:
        return open or not its_open and its_place == place

    def _aside(self, kind: int, ident: int, place: int, text: str = "") -> None:
        self.db.execute("INSERT OR REPLACE INTO asides VALUES(?,?,?,?,?)", (kind, ident, place, time.time(), text[:160]))

    @staticmethod
    def _current(kind: int, table: str) -> str:
        """SQL for "not out of date in this channel". Takes the channel."""
        return f" AND NOT EXISTS(SELECT 1 FROM asides a WHERE a.kind={kind} AND a.ident={table}.id AND a.place=?)"

    # What's left to do, and how it turned out, as this channel knows it. Where something has been said about it in private, nobody else is told that it's done, or that it isn't. Takes the channel, twice.
    _LEFT = f"CASE WHEN e.outcome='' AND NOT EXISTS(SELECT 1 FROM asides a WHERE a.kind={EPISODE} AND a.ident=e.id) THEN e.unfinished ELSE '' END"
    _TURNED_OUT = f"COALESCE((SELECT text FROM asides a WHERE a.kind={EPISODE} AND a.ident=e.id AND a.place=?), e.outcome)"

    def _entry(self, kind: int, ident: int) -> tuple[list[int], int, str] | None:
        """(owners, scope, words to file it under) for one memory, straight from its own row."""
        if kind in (FACT, OLD):
            row = self.db.execute("SELECT person,open,place,guild,text,slot FROM facts WHERE id=?", (ident,)).fetchone()
            return ([row[0]], self._scope(row[1], row[2], row[3]), f"{row[4]} {row[5]}") if row else None
        if kind == EVENT:
            row = self.db.execute("SELECT person,open,place,guild,text FROM events WHERE id=?", (ident,)).fetchone()
            return ([row[0]], self._scope(row[1], row[2], row[3]), row[4]) if row else None
        if kind == EPISODE:
            row = self.db.execute("SELECT open,place,guild,summary||' '||unfinished FROM episodes WHERE id=?", (ident,)).fetchone()
            owners = [p for (p,) in self.db.execute("SELECT person FROM episode_people WHERE episode=?", (ident,))]
            return (owners, self._scope(row[0], row[1], row[2]), row[3]) if row else None
        row = self.db.execute("SELECT open,place,guild,text FROM jokes WHERE id=?", (ident,)).fetchone()
        return ([-(row[2] or 1)], self._scope(row[0], row[1], row[2]), row[3]) if row else None

    TABLE = {FACT: "facts", OLD: "facts", EVENT: "events", EPISODE: "episodes", JOKE: "jokes"}

    def _file(self, kind: int, ident: int, vector=None) -> None:
        entry = self._entry(kind, ident)
        if entry:
            self.index.put(kind, ident, *entry)
            if vector:
                self.index.mean(kind, ident, entry[0], entry[1], vector)
            self.db.execute(f"UPDATE {self.TABLE[kind]} SET filed=? WHERE id=?", (2 if vector else 1, ident))

    def _unfile(self, kind: int, ident: int) -> None:
        entry = self._entry(kind, ident)
        for each in ((FACT, OLD) if kind in (FACT, OLD) else (kind,)) if entry else ():
            self.index.drop(each, ident, entry[0], entry[2])

    def _file_waiting(self) -> None:
        """Anything saved by an older version isn't filed yet."""
        with self.lock, self.db:
            for ident, text, ended, slot in self.db.execute("SELECT id,text,ended,slot FROM facts WHERE filed=0 AND merged IS NULL").fetchall():
                self.db.execute("UPDATE facts SET key=?, slot=? WHERE id=?", (plain(text), slot or slot_of(text), ident))
                self._file(OLD if ended else FACT, ident)
            for kind in (EVENT, EPISODE, JOKE):
                for (ident,) in self.db.execute(f"SELECT id FROM {self.TABLE[kind]} WHERE filed=0").fetchall():
                    self._file(kind, ident)

    def without_meaning(self, limit: int = 32) -> list[tuple[int, int, str]]:
        """(kind, id, text) for anything filed by its words but not yet by its meaning."""
        found = []
        for kind, sql in ((FACT, "SELECT id,text,ended FROM facts WHERE filed=1 AND merged IS NULL"), (EVENT, "SELECT id,text,0 FROM events WHERE filed=1"),
                          (EPISODE, "SELECT id,summary||' '||unfinished,0 FROM episodes WHERE filed=1"), (JOKE, "SELECT id,text,0 FROM jokes WHERE filed=1")):
            found += [(OLD if ended else kind, i, t) for i, t, ended in self._all(f"{sql} LIMIT ?", limit - len(found))]
        return found

    def set_meaning(self, kind: int, ident: int, vector) -> None:
        with self.lock, self.db:
            entry = self._entry(kind, ident)
            if entry:
                self.index.mean(kind, ident, entry[0], entry[1], vector)
                self.db.execute(f"UPDATE {self.TABLE[kind]} SET filed=2 WHERE id=?", (ident,))

    # Facts -------------------------------------------------------------------
    def settle_servers(self, servers: dict[int, int], only: int = 0) -> int:
        """Facts from before servers were told apart: files each under the server its channel is on, or the only server he's on. The rest are kept for `/memory show` alone. Returns how many moved."""
        with self.lock, self.db:
            moved = 0
            for (place,) in self.db.execute("SELECT DISTINCT place FROM facts WHERE guild=0 AND open=1").fetchall():
                guild = servers.get(place) or only or -1
                for table in ("terms", "prints"):
                    self.db.execute(f"UPDATE {table} SET scope=? WHERE kind IN (0,4) AND scope=0 AND ident IN (SELECT id FROM facts WHERE guild=0 AND open=1 AND place=?)", (-guild, place))
                moved += self.db.execute("UPDATE facts SET guild=? WHERE guild=0 AND open=1 AND place=?", (guild, place)).rowcount
            return moved

    def facts(self, person: int, place: int | None = None, limit: int = -1, offset: int = 0, guild: int = 0) -> list[Fact]:
        """What's true now, the most important first when only some are wanted. With `place`, only what may be used in that channel."""
        where, values = ("", ()) if place is None else (" AND (open=1 AND guild IN (0,?) OR place=?)" + self._current(FACT, "facts"), (guild, place, place))
        order = "id" if limit < 0 else "weight+MIN(seen,5) DESC, id DESC"
        rows = self._all(f"SELECT id,text,open,slot,place,created FROM facts WHERE person=? AND ended IS NULL{where} ORDER BY {order} LIMIT ? OFFSET ?", person, *values, limit, offset)
        return [Fact(i, t, bool(o), s, p, c) for i, t, o, s, p, c in rows]

    def count(self, person: int, place: int | None = None, guild: int = 0) -> int:
        where, values = ("", ()) if place is None else (" AND (open=1 AND guild IN (0,?) OR place=?)" + self._current(FACT, "facts"), (guild, place, place))
        return self._one(f"SELECT count(*) FROM facts WHERE person=? AND ended IS NULL{where}", person, *values)[0]

    def totals(self, person: int) -> dict[str, int]:
        """How much there is about one person, for their own eyes."""
        return {"facts": self.count(person), "archived": self._one("SELECT count(*) FROM facts WHERE person=? AND ended IS NOT NULL AND merged IS NULL", person)[0],
                "plans": self._one("SELECT count(*) FROM plans WHERE person=?", person)[0],
                "events": self._one("SELECT count(*) FROM events WHERE person=?", person)[0], "conversations": self._one("SELECT count(*) FROM episode_people WHERE person=?", person)[0]}

    def essentials(self, person: int, place: int, guild: int = 0) -> list[Fact]:
        """What to call them, and what they fly. Worth having to hand whatever is being talked about."""
        rows = self._all("SELECT id,text,open,slot,place,created FROM facts WHERE person=? AND ended IS NULL AND slot IN ('name','main aircraft','aircraft','sim') AND (open=1 AND guild IN (0,?) OR place=?)"
                         + self._current(FACT, "facts") + " ORDER BY slot='name' DESC, weight+MIN(seen,5) DESC, id DESC LIMIT 5", person, guild, place, place)
        return [Fact(i, t, bool(o), s, p, c) for i, t, o, s, p, c in rows]

    def is_on(self, person: int) -> bool:
        return not self._one("SELECT 1 FROM memory_off WHERE person=?", person)

    def switch(self, person: int, on: bool) -> None:
        self._do("DELETE FROM memory_off WHERE person=?" if on else "INSERT OR IGNORE INTO memory_off VALUES(?)", person)

    def allowed(self, person: int, text: str, asked: bool) -> str:
        """The tidied fact, or NotSaved."""
        text = re.sub(r"\s+", " ", str(text or "")).strip(" .")[:LONGEST]
        if len(text) < 3:
            raise NotSaved("there was nothing to remember")
        if not self.is_on(person):
            raise NotSaved("this person has turned their memory off, so nothing was saved. They can turn it on with /memory on")
        if SECRET.search(text):
            raise NotSaved("that looks private, so it wasn't saved")
        if SENSITIVE.search(text) and not asked:
            raise NotSaved("that's personal, so it's only saved if they ask for it to be remembered")
        if about_dave(text) or false_about_him(text):
            raise NotSaved("Dave's own story can't be changed from chat")
        if SENSITIVE.search(text) and SOMEONE_ELSE.match(text):
            raise NotSaved("I only keep that sort of thing when people tell me it about themselves")
        return text

    def remember(self, person: int, text: str, *, asked: bool = False, weight: int = 3, place: int = 0, open: bool = True, vector=None, episode: int | None = None,
                 sure: float = 0.75, until: float | None = None, guild: int = 0) -> str:
        """Returns the fact as saved, or '' if it was already known. Something newer replaces what it contradicts, and the old version is archived.
        Each server has its own, so nothing said on one can turn up on another."""
        text = self.allowed(person, text, asked)
        slot, key, now = slot_of(text), plain(text), time.time()
        with self.lock, self.db:
            same = [(i, bool(o), p) for i, o, p in self.db.execute("SELECT id,open,place FROM facts WHERE person=? AND key=? AND ended IS NULL AND guild IN (0,?)", (person, key, guild))]
            repeat = next((i for i, o, p in same if o or p == place or open), None)
            if repeat is None and vector:
                repeat = self._reworded(person, text, vector, place, guild)
            if repeat is not None:
                # Hearing it again makes it matter more. If it was private and they now say exactly that in the open, it's no longer private.
                opened = open and any(i == repeat and not o for i, o, _ in same)
                if opened:
                    self._refile(repeat, "UPDATE facts SET open=1, seen=seen+1, sure=MIN(0.99,MAX(sure,?)+0.05) WHERE id=?", sure, repeat)
                else:
                    self.db.execute("UPDATE facts SET seen=seen+1, sure=MIN(0.99,MAX(sure,?)+0.05) WHERE id=?", (sure, repeat))
                self.db.execute("DELETE FROM asides WHERE kind=? AND ident=? AND (place=? OR ?)", (FACT, repeat, place, open))        # it's true again
                self._supersede(person, slot, text, key, place, open, guild, until, now, keep=repeat)
                return ""
            self._supersede(person, slot, text, key, place, open, guild, until, now)
            ident = self.db.execute("INSERT INTO facts(person,created,text,slot,weight,place,open,key,episode,sure,until,guild) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (person, now, text, slot, max(1, min(5, int(weight))), place, int(open), key, episode, sure, until, guild)).lastrowid
            self._file(FACT, ident, vector)
        return text

    def _supersede(self, person: int, slot: str, text: str, key: str, place: int, open: bool, guild: int, until: float | None, now: float, keep: int = 0) -> None:
        """Retires what this replaces: for good where it was said, or only in this channel if it was said in private about something from the open."""
        if slot and not until and (slot in ONE or CHANGED.search(text) and not ALSO.search(text)):
            for old, its_open, its_place in self.db.execute("SELECT id,open,place FROM facts WHERE person=? AND slot=? AND ended IS NULL AND key<>? AND id<>? AND guild IN (0,?)", (person, slot, key, keep, guild)).fetchall():
                if self._may_change(open, place, its_open, its_place):
                    self._archive(old, now)
                elif its_open:
                    self._aside(FACT, old, place)

    def _reworded(self, person: int, text: str, vector, place: int, guild: int = 0) -> int | None:
        """A fact that already says this in slightly different words. Anything new in it means it isn't a repeat."""
        for hit in sorted(self.index.search(person, tuple({0, -guild, place}), text, vector, (FACT,)), key=lambda h: -h.meaning)[:5]:
            if hit.meaning <= 0.95:
                return None
            known, open, where = self.db.execute("SELECT text,open,place FROM facts WHERE id=?", (hit.ident,)).fetchone()
            if telling(known) == telling(text) and words(text) <= words(known) and (open or where == place):
                return hit.ident
        return None

    def _refile(self, ident: int, sql: str, *values) -> None:
        vector = self.index.meaning_of(FACT, ident)
        self._unfile(FACT, ident)
        self.db.execute(sql, values)
        self._file(FACT, ident, vector)

    def _archive(self, ident: int, when: float) -> None:
        """No longer true, but still there for "what did I used to fly?"."""
        vector = self.index.meaning_of(FACT, ident)
        self._unfile(FACT, ident)
        self.db.execute("UPDATE facts SET ended=? WHERE id=?", (when, ident))
        self._file(OLD, ident, vector)

    def expire(self) -> int:
        """Archive temporary facts whose time is up."""
        with self.lock, self.db:
            over = [i for (i,) in self.db.execute("SELECT id FROM facts WHERE until IS NOT NULL AND ended IS NULL AND until<?", (time.time(),))]
            for ident in over:
                self._archive(ident, time.time())
            return len(over)

    def no_longer(self, person: int, what: str, vector, place: int, guild: int = 0, open: bool = False) -> str | None:
        """Archive the fact somebody has just said isn't true any more, if it's clear which one they mean."""
        with self.lock, self.db:
            hits = sorted(self.index.search(person, tuple({0, -guild, place}), what, vector, (FACT,)), key=lambda h: -(h.meaning + 0.3 * h.shared))
            if not hits or hits[0].meaning < 0.5 and hits[0].shared < 0.6 or hits[0].shared == 0:
                return None
            text, its_open, its_place = self.db.execute("SELECT text,open,place FROM facts WHERE id=?", (hits[0].ident,)).fetchone()
            if self._may_change(open, place, its_open, its_place):
                self._archive(hits[0].ident, time.time())
            else:
                self._aside(FACT, hits[0].ident, place)
            return text

    def link(self, person: int, text: str, other: int) -> None:
        """Let somebody who is named in another person's fact see it and delete it."""
        self._do("INSERT OR IGNORE INTO linked SELECT id,? FROM facts WHERE person=? AND key=? AND ended IS NULL", other, person, plain(text))

    def said_about(self, person: int, guild: int, place: int) -> list[tuple[int, int, str]]:
        """(fact id, who said it, what) for things other people have said that name this person, where they could have heard it: in the open on this server, or in this very channel."""
        return self._all("SELECT f.id,f.person,f.text FROM facts f JOIN linked l ON l.fact=f.id WHERE l.person=? AND f.ended IS NULL AND (f.open=1 AND f.guild=? OR f.place=?) ORDER BY f.id", person, guild, place)

    def unlink(self, person: int, fact: int, guild: int, place: int) -> bool:
        """Delete someone else's fact because it is about you. Only one that `said_about` would show, or guessing numbers would tell them what's there."""
        with self.lock, self.db:
            if fact not in {ident for ident, _, _ in self.said_about(person, guild, place)}:
                return False
            self._delete(FACT, fact)
            return True

    def correct(self, person: int, ident: int, text: str) -> str | None:
        """The person's own correction of one of their own facts."""
        text = self.allowed(person, text, asked=True)
        with self.lock, self.db:
            if not self.db.execute("SELECT 1 FROM facts WHERE person=? AND id=? AND ended IS NULL", (person, ident)).fetchone():
                return None
            self._unfile(FACT, ident)
            self.db.execute("UPDATE facts SET text=?, key=?, slot=?, seen=seen+1 WHERE id=?", (text, plain(text), slot_of(text), ident))
            self._file(FACT, ident)
        return text

    # Forgetting, which is for good ----------------------------------------------
    def _delete(self, kind: int, ident: int) -> None:
        self.db.execute("DELETE FROM rested WHERE kind=? AND ident=?", (FACT if kind == OLD else kind, ident))
        if kind == PLAN:
            self.db.execute("DELETE FROM plans WHERE id=?", (ident,))
            self.db.execute("DELETE FROM brought_up WHERE kind=? AND ident=?", (PLAN, ident))
            return
        self._unfile(kind, ident)
        self.db.execute(f"DELETE FROM {self.TABLE[kind]} WHERE id=?", (ident,))
        self.db.execute("DELETE FROM brought_up WHERE kind=? AND ident=?", (FACT if kind == OLD else kind, ident))
        if kind in (FACT, OLD):
            self.db.execute("DELETE FROM linked WHERE fact=?", (ident,))
            for (copy,) in self.db.execute("SELECT id FROM facts WHERE merged=?", (ident,)).fetchall():
                self._delete(OLD, copy)
        elif kind in (EPISODE, JOKE):
            table, key = ("episode_people", "episode") if kind == EPISODE else ("joke_people", "joke")
            self.db.execute(f"DELETE FROM {table} WHERE {key}=?", (ident,))

    def _matching(self, person: int, about: str) -> list[tuple[int, int]]:
        """(kind, id) of everything of this person's that matches the words: half of them for a fact, all of them for a conversation."""
        wanted = {w for w in words(about) if len(w) > 2 and w not in {"forget", "thing", "everyt"}}
        found: dict[tuple[int, int], int] = {}
        for word in wanted:
            for row in self.db.execute("SELECT kind,ident FROM terms WHERE owner=? AND term=?", (person, word)):
                found[row] = found.get(row, 0) + 1
        enough = {kind: (len(wanted) + 1) // 2 if kind in (FACT, OLD, EVENT) else len(wanted) for kind in range(5)}
        chosen = [row for row, count in found.items() if count >= enough[row[0]]]
        for (joke,) in self.db.execute("SELECT joke FROM joke_people WHERE person=?", (person,)) if wanted else ():
            text = self.db.execute("SELECT text FROM jokes WHERE id=?", (joke,)).fetchone()
            if text and wanted <= words(text[0]):
                chosen.append((JOKE, joke))
        for ident, text in self.db.execute("SELECT id,text FROM plans WHERE person=?", (person,)) if wanted else ():
            if len(wanted & words(text)) >= (len(wanted) + 1) // 2:
                chosen.append((PLAN, ident))
        return chosen

    def matching(self, person: int, about: str | None = None) -> int:
        """How many memories forget() would delete, for asking first."""
        with self.lock:
            return len(self._matching(person, about)) if about else sum(self.totals(person).values())

    def forget(self, person: int, about: str | None = None, ident: int | None = None) -> int:
        """Forget one thing, whatever matches `about`, or everything. Only ever this person's own, and older versions go too. Returns how many went."""
        with self.lock, self.db:
            if ident is not None:
                row = self.db.execute("SELECT slot FROM facts WHERE person=? AND id=?", (person, ident)).fetchone()
                chosen = [(FACT, ident)] if row else []
            elif about is not None:
                chosen = self._matching(person, about)
            else:
                return self._forget_everything(person)
            slots = {self.db.execute("SELECT slot FROM facts WHERE id=?", (i,)).fetchone()[0] for k, i in chosen if k in (FACT, OLD)} & set(ONE)
            older = [(OLD, i) for slot in slots for (i,) in self.db.execute("SELECT id FROM facts WHERE person=? AND slot=? AND ended IS NOT NULL", (person, slot))]
            for kind, one in dict.fromkeys([*chosen, *older]):
                self._delete(kind, one)
            return len(chosen)

    def _forget_everything(self, person: int) -> int:
        gone = 0
        for kind, sql in ((FACT, "SELECT id FROM facts WHERE person=?"), (EVENT, "SELECT id FROM events WHERE person=?"), (EPISODE, "SELECT episode FROM episode_people WHERE person=?"),
                          (JOKE, "SELECT joke FROM joke_people WHERE person=?"), (FACT, "SELECT fact FROM linked WHERE person=?")):
            for (ident,) in self.db.execute(sql, (person,)).fetchall():
                self._delete(kind, ident)
                gone += 1
        gone += self.db.execute("SELECT count(*) FROM plans WHERE person=?", (person,)).fetchone()[0]
        for table, column in (("terms", "owner"), ("prints", "owner"), ("linked", "person"), ("corrections", "person"), ("style", "person"), ("plans", "person"), ("landed", "person"), ("last_seen", "person")):
            self.db.execute(f"DELETE FROM {table} WHERE {column}=?", (person,))
        return gone

    # Things people did, conversations and in-jokes ----------------------------------
    def add_event(self, person: int, guild: int, place: int, open: bool, text: str, *, weight: int = 2, vector=None, episode: int | None = None, when: float | None = None,
                  because: str = "") -> str:
        """Something they did or that happened to them. Kept each time it happens, which is how he notices habits. '' if today's is already there."""
        text, when = self.allowed(person, text, False), when or time.time()
        with self.lock, self.db:
            if self.db.execute("SELECT 1 FROM events WHERE person=? AND key=? AND created>? AND guild=? AND (open=1 OR place=? AND ?=0)", (person, plain(text), when - 20 * 3600, guild, place, int(open))).fetchone():
                return ""
            ident = self.db.execute("INSERT INTO events(person,guild,place,open,created,text,key,weight,episode,because) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                    (person, guild, place, int(open), when, text, plain(text), max(1, min(5, int(weight))), episode, because if because and not SENSITIVE.search(because) and not SECRET.search(because) else "")).lastrowid
            self._file(EVENT, ident, vector)
        return text

    def add_episode(self, guild: int, place: int, open: bool, people: list[int], summary: str, unfinished: str = "", vector=None, when: float | None = None) -> int:
        if false_about_him(f"{summary} {unfinished}"):              # "Dave said that Chardonnay is his wife" isn't something to remember
            return 0
        with self.lock, self.db:
            ident = self.db.execute("INSERT INTO episodes(guild,place,open,created,summary,unfinished) VALUES(?,?,?,?,?,?)",
                                    (guild, place, int(open), when or time.time(), summary, unfinished)).lastrowid
            self.db.executemany("INSERT INTO episode_people VALUES(?,?)", [(ident, p) for p in set(people)])
            self._file(EPISODE, ident, vector)
        return ident

    def episodes(self, person: int, guild: int, place: int, limit: int = 5) -> list[Episode]:
        """The latest conversations this person was in and that may be mentioned here: this channel's own, or ones held in the open."""
        return [Episode(*row) for row in self._all(
            f"SELECT e.id,e.created,e.summary,{self._LEFT} FROM episode_people p JOIN episodes e ON p.episode=e.id "
            "WHERE p.person=? AND e.guild=? AND (e.place=? OR e.open=1) ORDER BY p.episode DESC LIMIT ?", person, guild, place, limit)]

    def loose_end(self, person: int, guild: int, place: int, name: str = "") -> Episode | None:
        """Something this person, and not somebody else in the chat, left unfinished in the last week that Dave hasn't asked about yet."""
        row = self._one("SELECT e.id,e.created,e.summary,e.unfinished FROM episode_people p JOIN episodes e ON p.episode=e.id WHERE p.person=? AND e.guild=? AND (e.place=? OR e.open=1) "
                        f"AND e.unfinished<>'' AND e.asked=0 AND NOT EXISTS(SELECT 1 FROM asides a WHERE a.kind={EPISODE} AND a.ident=e.id) AND e.created BETWEEN ? AND ? AND (instr(lower(e.unfinished),lower(?)) OR (SELECT count(*) FROM episode_people x WHERE x.episode=e.id)=1) "
                        "ORDER BY p.episode DESC LIMIT 1", person, guild, place, time.time() - 7 * 86400, time.time() - 6 * 3600, name or "\0")
        return Episode(*row) if row else None

    def asked_about(self, episode: int) -> None:
        self._do("UPDATE episodes SET asked=1 WHERE id=?", episode)

    def add_joke(self, guild: int, place: int, open: bool, people: list[int], text: str, vector=None) -> None:
        if false_about_him(text):
            return
        with self.lock, self.db:
            if self.db.execute("SELECT 1 FROM jokes WHERE guild=? AND lower(text)=lower(?) AND (open=1 OR place=? AND ?=0)", (guild, text, place, int(open))).fetchone():
                return
            ident = self.db.execute("INSERT INTO jokes(guild,place,open,created,text) VALUES(?,?,?,?,?)", (guild, place, int(open), time.time(), text)).lastrowid
            self.db.executemany("INSERT INTO joke_people VALUES(?,?)", [(ident, p) for p in set(people)])
            self._file(JOKE, ident, vector)

    def jokes(self, guild: int, place: int, limit: int = 20) -> list[Fact]:
        return [Fact(i, t, bool(o), "", p, c) for i, t, o, p, c in
                self._all("SELECT id,text,open,place,created FROM jokes WHERE guild=? AND (place=? OR open=1) ORDER BY id DESC LIMIT ?", guild, place, limit)]

    # Bringing things to mind -------------------------------------------------------
    def _row(self, kind: int, ident: int, person: int, guild: int, place: int):
        """(text, created, weight, seen, unfinished), checked again here to be this person's and allowed in this channel."""
        if kind in (FACT, OLD):
            return self.db.execute("SELECT text,COALESCE(ended,created),weight,seen,'',sure,'' FROM facts WHERE id=? AND person=? AND merged IS NULL AND (ended IS NULL)=? AND (open=1 AND guild IN (0,?) OR place=?)",
                                   (ident, person, kind == FACT, guild, place)).fetchone()
        if kind == EVENT:
            return self.db.execute("SELECT text,created,weight,1,'',1,because FROM events WHERE id=? AND person=? AND (open=1 AND guild=? OR place=?)", (ident, person, guild, place)).fetchone()
        if kind == EPISODE:
            return self.db.execute(f"SELECT e.summary,e.created,3,1,{self._LEFT},1,{self._TURNED_OUT} FROM episodes e JOIN episode_people p ON p.episode=e.id AND p.person=? "
                                   "WHERE e.id=? AND e.guild=? AND (e.open=1 OR e.place=?)", (place, person, ident, guild, place)).fetchone()
        return self.db.execute("SELECT text,created,3,1,'',1,'' FROM jokes WHERE id=? AND guild=? AND (open=1 OR place=?)", (ident, guild, place)).fetchone()

    def recall(self, person: int, guild: int, place: int, text: str, vector=None, *, limit: int = 5, enough: float = 0.3, past: bool = False, jokes: bool = False,
               follow: bool = False) -> list[Memory]:
        """What this message brings to mind, best first, from everything he has ever kept about this person that may be used here.

        What it's about decides whether something comes up at all. Importance, how often it has come up and how recent it is only settle the order, so an old memory is never out of reach.
        `past` includes things that have stopped being true. `follow` goes on from what it finds to other times the same thing came up.
        """
        self.expire()
        with self.lock:
            scopes = tuple({0, place, -guild})
            hits = [(person, h) for h in self.index.search(person, scopes, text, vector, (FACT, EPISODE, EVENT, OLD) if past else (FACT, EPISODE, EVENT))]
            if jokes and guild:
                hits += [(-guild, h) for h in self.index.search(-guild, scopes, text, vector, (JOKE,))]
            found = self._weigh(hits, person, guild, place, enough, limit, past)
            if follow and found and found[0].score >= 0.4:
                lead = found[0]
                near = self.index.meaning_of(lead.kind, lead.id)
                known = {(m.kind, m.id) for m in found}
                more = self.index.search(person, scopes, "", near, (FACT, EPISODE, EVENT))
                extra = self._weigh([(person, h) for h in more if (h.kind, h.ident) not in known], person, guild, place, 0.55, 3)
                extra += [m for m in self._same_chat(lead, person, guild, place) if (m.kind, m.id) not in known]
                found += extra[:4]
            coming = self.plans_about(person, guild, place, text, vector, past=past or follow)
            return sorted([*found, *coming], key=lambda m: -m.score)[:limit + len(coming)] if coming else found

    def _weigh(self, hits, person: int, guild: int, place: int, enough: float, limit: int, past: bool = False) -> list[Memory]:
        now, ranked, meant = time.time(), [], any(hit.meaning for _, hit in hits)
        for _, hit in hits:
            if not (hit.meaning >= enough or hit.shared >= 0.34 or hit.rare and hit.shared >= 0.2 and (hit.meaning >= 0.1 or not meant)):
                continue
            row = self._row(hit.kind, hit.ident, person, guild, place)
            if row:
                text, when, weight, seen, unfinished, sure, because = row
                kind = hit.kind
                if kind == FACT and (changed := self.db.execute("SELECT created FROM asides WHERE kind=? AND ident=? AND place=?", (FACT, hit.ident, place)).fetchone()):
                    if not past:
                        continue
                    kind, when = OLD, changed[0]
                recent = 0.5 ** (max(0.0, now - when) / (120 * 86400))
                score = hit.meaning + 0.3 * hit.shared + 0.04 * (weight - 3) + 0.01 * min(seen, 6) + 0.05 * recent + 0.05 * (sure - 0.75) + 0.05 * (kind == OLD)      # only there when they asked about the past
                about = {"outcome": because} if hit.kind == EPISODE else {"because": because}
                ranked.append(Memory(kind, hit.ident, text, when, score, hit.meaning, sure, unfinished=unfinished, **about))
        ranked.sort(key=lambda m: -m.score)
        chosen: list[Memory] = []
        meanings: list = []
        days: list[set[int]] = []
        for memory in ranked:
            vector = self.index.meaning_of(memory.kind, memory.id)
            alike = next((i for i, v in enumerate(meanings) if v is not None and vector is not None and memory.kind == chosen[i].kind and cosine(v, vector) > 0.8), None)
            if alike is not None:                   # the same sort of thing again, so it counts towards a habit and doesn't crowd out the rest
                if memory.kind == EVENT:
                    days[alike].add(_day_of(memory.when))
                    chosen[alike].times = len(days[alike])
                    chosen[alike].when = max(chosen[alike].when, memory.when)
                    continue
                if memory.kind != FACT or telling(memory.text) == telling(chosen[alike].text):
                    continue
            if len(chosen) < limit:
                chosen.append(memory)
                meanings.append(vector)
                days.append({_day_of(memory.when)})
        return chosen

    def _same_chat(self, lead: Memory, person: int, guild: int, place: int) -> list[Memory]:
        """What else came up in the conversation this memory comes from."""
        episode = lead.id if lead.kind == EPISODE else (self.db.execute(f"SELECT episode FROM {self.TABLE[lead.kind]} WHERE id=?", (lead.id,)).fetchone() or [None])[0] if lead.kind in (FACT, EVENT, OLD) else None
        if episode is None:
            return []
        rows = [(EPISODE, episode)] + [(kind, i) for kind in (EVENT, FACT) for (i,) in
                                       self.db.execute(f"SELECT id FROM {self.TABLE[kind]} WHERE episode=? AND person=? ORDER BY weight DESC LIMIT 3", (episode, person))]
        found = []
        for kind, ident in rows:
            row = self._row(kind, ident, person, guild, place)
            if kind == FACT and self.db.execute("SELECT 1 FROM asides WHERE kind=? AND ident=? AND place=?", (FACT, ident, place)).fetchone():
                continue
            if row and (kind, ident) != (lead.kind, lead.id):
                found.append(Memory(kind, ident, row[0], row[1], lead.score - 0.1, sure=row[5], unfinished=row[4], **({"outcome": row[6]} if kind == EPISODE else {"because": row[6]})))
        return found

    def out_of_the_blue(self, person: int, guild: int, place: int, days: int = 14) -> Memory | None:
        """One good thing to bring up on a quiet hello: recent, or important, and not something he has mentioned lately."""
        fresh = time.time() - days * 86400
        rows = [(kind, *row) for kind, sql, values in (
            (EVENT, "SELECT id,text,created FROM events x WHERE person=? AND (open=1 AND guild=? OR place=?) AND created BETWEEN ? AND ? {} ORDER BY weight DESC, id DESC LIMIT 6",
             (person, guild, place, time.time() - 30 * 86400, time.time() - 4 * 3600)),
            (JOKE, "SELECT x.id,x.text,x.created FROM joke_people p JOIN jokes x ON x.id=p.joke WHERE p.person=? AND x.guild=? AND (x.open=1 OR x.place=?) AND x.created<? {} ORDER BY x.id DESC LIMIT 6",
             (person, guild, place, time.time() - 86400)))
            for row in self._all(sql.format(f"AND NOT EXISTS(SELECT 1 FROM brought_up b WHERE b.kind={kind} AND b.ident=x.id AND b.at>{fresh})"), *values)]
        if not rows:
            return None
        kind, ident, text, when = random.choice(rows)
        return Memory(kind, ident, text, when, 0.3)

    def lately(self, memories: list[Memory], days: float = 2) -> list[Memory]:
        """Leaves out what he brought up in the last couple of days, so that he doesn't harp on. The more often he has used something, the longer it's left: 2 days, then 4, 8, 16 and at most 45."""
        fresh = []
        for m in memories:
            times = (self._one("SELECT times FROM rested WHERE kind=? AND ident=?", m.kind, m.id) or (0,))[0]
            wait = min(45.0, days * 2 ** max(0, times - 1)) if days else 0
            if not self._one("SELECT 1 FROM brought_up WHERE kind=? AND ident=? AND at>?", m.kind, m.id, time.time() - wait * 86400):
                fresh.append(m)
        return fresh

    def bring_up(self, memories: list[Memory]) -> None:
        now = time.time()
        with self.lock, self.db:
            for m in memories:
                last = self.db.execute("SELECT at FROM brought_up WHERE kind=? AND ident=?", (m.kind, m.id)).fetchone()
                again = bool(last) and now - last[0] < 120 * 86400      # funny again after four months
                self.db.execute("INSERT OR REPLACE INTO brought_up(kind,ident,at) VALUES(?,?,?)", (m.kind, m.id, now))
                self.db.execute("INSERT INTO rested(kind,ident,times) VALUES(?,?,1) ON CONFLICT(kind,ident) DO UPDATE SET times=CASE WHEN ? THEN times+1 ELSE 1 END", (m.kind, m.id, int(again)))

    def rest(self, memories: list[tuple[int, int]], days: float = 180) -> None:
        """They've had enough of hearing about it. It isn't forgotten, and they can still ask, but he won't be the one to bring it up."""
        with self.lock, self.db:
            self.db.executemany("INSERT INTO rested(kind,ident,times,until) VALUES(?,?,1,?) ON CONFLICT(kind,ident) DO UPDATE SET until=excluded.until", [(kind, ident, time.time() + days * 86400) for kind, ident in memories])

    def not_resting(self, memories: list[Memory]) -> list[Memory]:
        return [m for m in memories if not self._one("SELECT 1 FROM rested WHERE kind=? AND ident=? AND until>?", m.kind, m.id, time.time())]

    # What people have coming up ----------------------------------------------------
    def add_plan(self, person: int, guild: int, place: int, open: bool, text: str, starts: float, ends: float, vector=None, rough: bool = False) -> str:
        """Hearing about the same thing again updates its date, so a trip that has moved isn't remembered twice. '' if nothing's new.

        A new date given in a private channel makes a memory of its own there, and the one everybody can see keeps the date it had."""
        text = self.allowed(person, text, False)
        key = plain(text)
        with self.lock, self.db:
            rows = self.db.execute("SELECT id,key,starts,vec,text,open,place FROM plans WHERE person=? AND guild=? AND ends>? AND told<4 AND (open=1 OR place=? OR ?)" + self._current(PLAN, "plans") + " ORDER BY place=? DESC, id DESC",
                                   (person, guild, time.time(), place, int(open), place, place)).fetchall()
            alike = likeness(vector, [r[3] for r in rows])
            # The same thing only if one says everything the other does. "Flying to Oslo" on Friday and "flying to Rome" on Saturday are two trips, however alike they sound.
            same = [r for r, close in zip(rows, alike) if r[1] == key or (words(r[4]) <= words(text) or words(text) <= words(r[4])) and telling(r[4]) == telling(text) and (close > 0.8 or abs(r[2] - starts) < 1.5 * 86400)]
            mine = next((r for r in same if bool(r[5]) == open and (open or r[6] == place)), None)
            for row in same:
                if row is mine:
                    continue
                if not open and abs(row[2] - starts) < 86400 / 2:
                    return ""                                               # nothing they haven't already said in front of everyone
                if self._may_change(open, place, row[5], row[6]):
                    self.db.execute("UPDATE plans SET told=told|4 WHERE id=?", (row[0],))      # they've now said something else in the open
                else:
                    self._aside(PLAN, row[0], place)
            if mine:
                moved = abs(mine[2] - starts) > 86400 / 2
                self.db.execute("UPDATE plans SET starts=?, ends=?, rough=?, told=CASE WHEN ? THEN 0 ELSE told END WHERE id=?", (starts, ends, int(rough), int(moved), mine[0]))
                return text if moved else ""
            self.db.execute("INSERT INTO plans(person,guild,place,open,created,text,key,starts,ends,vec,rough) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (person, guild, place, int(open), time.time(), text, key, starts, ends, pack(vector) if vector else None, int(rough)))
        return text

    _PLANS = ("SELECT id,text,starts,ends,vec,told,rough FROM plans WHERE person=? AND (open=1 AND guild=? OR place=?) AND told<4 "
              f"AND NOT EXISTS(SELECT 1 FROM asides a WHERE a.kind={PLAN} AND a.ident=plans.id AND a.place=?)")
    # Something from the open that has since changed in private somewhere. He may be wrong about it, so he doesn't bring it up himself anywhere, and says nothing about why.
    _SETTLED = f" AND NOT EXISTS(SELECT 1 FROM asides a WHERE a.kind={PLAN} AND a.ident=plans.id)"

    def plans(self, person: int, guild: int, place: int) -> list[Memory]:
        """Everything still to come that may be mentioned here, soonest first."""
        return [Memory(PLAN, i, t, s, 0, ends=e, rough=bool(r)) for i, t, s, e, _, _, r in self._all(self._PLANS + " AND ends>? ORDER BY starts", person, guild, place, place, time.time())]

    def worth_asking(self, person: int, guild: int, place: int, now: float | None = None) -> tuple[Memory, bool] | None:
        """(plan, whether it's over) for something worth a word: it has just happened and he hasn't asked, or it's in the next three days and he hasn't mentioned it."""
        now = now or time.time()
        over = self._one(self._PLANS + self._SETTLED + " AND told&2=0 AND ends BETWEEN ? AND ? ORDER BY ends DESC LIMIT 1", person, guild, place, place, now - 21 * 86400, now)
        row = over or self._one(self._PLANS + self._SETTLED + " AND told&1=0 AND ends>? AND starts<? ORDER BY starts LIMIT 1", person, guild, place, place, now, now + 3 * 86400)
        return (Memory(PLAN, row[0], row[1], row[2], 0.6, ends=row[3], rough=bool(row[6])), bool(over)) if row else None

    def told_plan(self, ident: int, over: bool) -> None:
        self._do("UPDATE plans SET told=told|? WHERE id=?", 2 if over else 1, ident)

    def plans_about(self, person: int, guild: int, place: int, text: str, vector=None, past: bool = False) -> list[Memory]:
        rows = self._all(self._PLANS + ("" if past else self._SETTLED + " AND ends>?") + " ORDER BY ends DESC", person, guild, place, place, *(() if past else (time.time() - 14 * 86400,)))
        asked, found = words(text), []
        for (ident, said, starts, ends, _, _, rough), close in zip(rows, likeness(vector, [r[4] for r in rows])):
            shared = len(asked & words(said)) / (len(asked) or 1)
            if close >= 0.4 or shared >= 0.34:
                found.append(Memory(PLAN, ident, said, starts, close + 0.3 * shared, close, ends=ends, rough=bool(rough)))
        return sorted(found, key=lambda m: -m.score)[:2]

    def plan_off(self, person: int, guild: int, place: int, text: str, vector=None, open: bool = False) -> str | None:
        """It isn't happening. Only if it's clear which one they mean. Called off in private, it's off in that channel, and he stops bringing it up everywhere else without saying why."""
        if not self.is_on(person):
            return None
        rows = self._all(self._PLANS + " AND ends>?", person, guild, place, place, time.time())
        close = likeness(vector, [r[4] for r in rows])
        fits = sorted(((c + 0.5 * bool(words(text) & words(r[1])), r) for r, c in zip(rows, close)), key=lambda p: -p[0])
        if not fits or fits[0][0] < 0.5:
            return None
        ident = fits[0][1][0]
        with self.lock, self.db:
            its_open, its_place = self.db.execute("SELECT open,place FROM plans WHERE id=?", (ident,)).fetchone()
            if self._may_change(open, place, its_open, its_place):
                self.db.execute("UPDATE plans SET told=told|4 WHERE id=?", (ident,))
            else:
                self._aside(PLAN, ident, place)
        return fits[0][1][1]

    # Things left unfinished ---------------------------------------------------------
    def finished(self, person: int, guild: int, place: int, text: str, name: str = "", open: bool = False) -> int:
        """They've said something is done, so anything he had down as still to do that it matches is closed, and he won't ask about it. Returns how many.

        What they said is kept with it only where it was said. Said in private about something from the open, it stays in that channel, and elsewhere he just stops asking."""
        if not self.is_on(person):
            return 0
        said, closed = words(text), 0
        rows = self._all("SELECT e.id,e.unfinished,e.open,e.place FROM episode_people p JOIN episodes e ON p.episode=e.id WHERE p.person=? AND e.guild=? AND (e.place=? OR e.open=1) AND e.unfinished<>'' AND e.outcome='' "
                         f"AND NOT EXISTS(SELECT 1 FROM asides a WHERE a.kind={EPISODE} AND a.ident=e.id AND a.place=?) AND e.created>? ORDER BY e.id DESC", person, guild, place, place, time.time() - 180 * 86400)
        for ident, left, its_open, its_place in rows:
            need = words(re.sub(rf"\b(?:{re.escape(name) or 'x'}|needs?|has|have|still|wants?|going|got|to|fix|finish|sort|do)\b", " ", left, flags=re.I))
            if need and len(need & said) >= max(1, round(0.5 * len(need))):
                with self.lock, self.db:
                    if self._may_change(open, place, its_open, its_place):
                        self.db.execute("UPDATE episodes SET outcome=?, asked=1 WHERE id=?", (text[:160], ident))
                    else:
                        self._aside(EPISODE, ident, place, text)
                closed += 1
        return closed

    # What he's said he thinks ---------------------------------------------------------
    def add_view(self, guild: int, place: int, open: bool, topic: str, text: str, vector=None) -> None:
        """His own opinion, kept apart from anything about anybody. A newer one on the same thing replaces it."""
        if slips(text):
            return
        with self.lock, self.db:
            self.db.execute("DELETE FROM views WHERE guild=? AND key=? AND (open=? AND (open=1 OR place=?))", (guild, plain(topic), int(open), place))
            self.db.execute("INSERT INTO views(guild,place,open,created,topic,key,text,vec) VALUES(?,?,?,?,?,?,?,?)", (guild, place, int(open), time.time(), topic[:160], plain(topic), text[:240], pack(vector) if vector else None))

    def view_on(self, guild: int, place: int, topic: str, vector=None) -> str:
        """What he has said here before about the same thing, or ''."""
        rows = self._all("SELECT key,text,vec,topic FROM views WHERE guild=? AND (open=1 OR place=?) ORDER BY id DESC", guild, place)
        exact = next((t for k, t, _, _ in rows if k == plain(topic)), "")
        if exact or not rows:
            return exact
        close = likeness(vector, [r[2] for r in rows])
        best = max(range(len(rows)), key=close.__getitem__)
        return rows[best][1] if close[best] >= 0.72 and words(topic) & words(rows[best][3]) else ""

    # Company ----------------------------------------------------------------------------
    def together(self, guild: int, place: int, one: int, other: int) -> tuple[int, Episode | None]:
        """How many conversations these two have both been in, and the last one that may be mentioned here."""
        if not (self.is_on(one) and self.is_on(other)):
            return 0, None
        where = "FROM episode_people one JOIN episode_people two ON one.episode=two.episode JOIN episodes e ON e.id=one.episode WHERE one.person=? AND two.person=? AND e.guild=? AND (e.open=1 OR e.place=?)"
        count = self._one(f"SELECT count(*) {where}", one, other, guild, place)[0]
        row = self._one(f"SELECT e.id,e.created,e.summary,{self._LEFT} {where} ORDER BY e.id DESC LIMIT 1", one, other, guild, place) if count else None
        return count, Episode(*row) if row else None

    def seen(self, person: int, guild: int) -> float:
        """Days since this person last spoke to him here, or 0 if this is the first time. Notes that they have now."""
        now, last = time.time(), self._one("SELECT at FROM last_seen WHERE person=? AND guild=?", person, guild)
        self._do("INSERT INTO last_seen VALUES(?,?,?) ON CONFLICT(person,guild) DO UPDATE SET at=excluded.at", person, guild, now)
        return (now - last[0]) / 86400 if last else 0.0

    # What makes them laugh -----------------------------------------------------------------
    def tried_joke(self, person: int, kind: str) -> None:
        self._do("INSERT INTO landed VALUES(?,?,1,0) ON CONFLICT(person,kind) DO UPDATE SET tried=tried+1", person, kind)

    def laughed(self, person: int, kind: str) -> None:
        self._do("UPDATE landed SET hit=MIN(tried,hit+1) WHERE person=? AND kind=?", person, kind)

    def humour(self, person: int) -> str:
        """What goes down well with this person, once there's enough to go on. Most jokes get no reaction at all in a group chat, so it's how the kinds compare that counts."""
        rows = self._all("SELECT kind,tried,hit FROM landed WHERE person=? AND tried>=8", person)
        tried, hits = sum(r[1] for r in rows), sum(r[2] for r in rows)
        if tried < 20 or hits < 4 or len(rows) < 2:
            return ""
        usual = hits / tried
        best = max(rows, key=lambda r: r[2] / r[1])
        worst = min(rows, key=lambda r: r[2] / r[1])
        ways = [JOKES[best[0]][0]] if best[0] in JOKES and best[2] / best[1] >= 1.4 * usual else []
        ways += [JOKES[worst[0]][1]] if worst[0] in JOKES and worst[1] >= 12 and worst[2] / worst[1] <= 0.4 * usual else []
        return ", ".join(ways)

    # Which of his own messages are safe to show the online model -----------------------
    def mark_public(self, message: int) -> None:
        self._do("INSERT OR IGNORE INTO public_replies VALUES(?)", message)

    def is_public(self, message: int) -> bool:
        """False unless it's certain, so anything that was never marked stays at home."""
        return bool(self._one("SELECT 1 FROM public_replies WHERE message=?", message))

    # Which channels have a conversation waiting to be remembered ---------------
    def mark(self, place: int, guild: int, open: bool, before: int, at: float) -> None:
        self._do("INSERT INTO due VALUES(?,?,?,?,?) ON CONFLICT(place) DO UPDATE SET at=excluded.at, open=MIN(open,excluded.open), after=MIN(after,excluded.after)", place, guild, int(open), before, at)

    def due(self, now: float) -> list[tuple[int, int, bool, int]]:
        return [(p, g, bool(o), a) for p, g, o, a in self._all("SELECT place,guild,open,after FROM due WHERE at<=? ORDER BY at", now)]

    def done(self, place: int) -> None:
        self._do("DELETE FROM due WHERE place=?", place)

    def postpone(self, place: int, at: float) -> None:
        self._do("UPDATE due SET at=? WHERE place=?", at, place)

    # Manners -------------------------------------------------------------------
    def manners(self, person: int) -> Manners:
        row = self._one("SELECT told,hinted,banter,clean,length,called_only FROM manners WHERE person=?", person)
        return Manners(bool(row[0]), row[1], bool(row[2]), bool(row[3]), row[4], bool(row[5])) if row else Manners()

    def channel(self, place: int) -> tuple[str, str, int] | None:
        """How much he joins in there, if anybody has chosen."""
        return self._one("SELECT level,sensitivity,cooldown FROM channels WHERE place=?", place)

    def set_channel(self, place: int, guild: int, level: str, sensitivity: str, cooldown: int) -> None:
        self._do("INSERT OR REPLACE INTO channels VALUES(?,?,?,?,?,?)", place, guild, level, sensitivity, cooldown, time.time())

    def set_manners(self, person: int, **changes) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO manners(person) VALUES(?)", (person,))
            for name, value in changes.items():
                assert name in Manners.__dataclass_fields__
                self.db.execute(f"UPDATE manners SET {name}=? WHERE person=?", (value if isinstance(value, (str, float)) else int(value), person))

    def heard_talking(self, person: int, words_said: int, swore: bool, laughed: bool) -> None:
        self._do("INSERT INTO style VALUES(?,1,?,?,?) ON CONFLICT(person) DO UPDATE SET said=said+1, words=words+excluded.words, swore=swore+excluded.swore, laughed=laughed+excluded.laughed",
                 person, words_said, int(swore), int(laughed))

    def usual_words(self, person: int) -> float:
        """How many words this person normally uses at a time. 0 until he has heard enough to say."""
        said, spoken = self._one("SELECT said,words FROM style WHERE person=?", person) or (0, 0)
        return spoken / said if said >= 15 else 0

    def style(self, person: int) -> str:
        """How somebody talks, once he has heard enough of it to say."""
        said, spoken, swore, laughed = self._one("SELECT said,words,swore,laughed FROM style WHERE person=?", person) or (0, 0, 0, 0)
        if said < 15:
            return ""
        ways = ["swears a lot, so you can too" if swore / said > 0.2 else "hardly ever swears, so go easy" if swore / said < 0.02 else ""]
        ways += ["laughs at most things" if laughed / said > 0.25 else "", "says things in a few words" if spoken / said < 6 else "likes a proper natter" if spoken / said > 22 else ""]
        return ", ".join(w for w in ways if w)

    # Corrections for everybody, waiting for someone in charge ------------------
    def suggest(self, person: int, author: str, text: str) -> int:
        with self.lock, self.db:
            self.db.execute("DELETE FROM corrections WHERE id IN (SELECT id FROM corrections ORDER BY id DESC LIMIT -1 OFFSET 49)")
            return self.db.execute("INSERT INTO corrections(person,author,created,text) VALUES(?,?,?,?)", (person, author, time.time(), text[:500])).lastrowid

    def suggestions(self) -> list[tuple[int, str, str]]:
        return self._all("SELECT id,author,text FROM corrections ORDER BY id")

    def settle(self, ident: int) -> tuple[str, str] | None:
        row = self._one("SELECT author,text FROM corrections WHERE id=?", ident)
        if row:
            self._do("DELETE FROM corrections WHERE id=?", ident)
        return row

    # Running jokes that belong to one person, set by whoever runs the server and stoppable by that person -----
    def signoff(self, person: int) -> str | None:
        row = self._one("SELECT style FROM signoffs WHERE person=? AND stopped=0", person)
        return row[0] if row else None

    def set_signoff(self, person: int, style: str | None) -> bool:
        """False if this person has said they don't want one."""
        row = self._one("SELECT stopped FROM signoffs WHERE person=?", person)
        if row and row[0]:
            return False
        if style is None:
            self._do("DELETE FROM signoffs WHERE person=?", person)
        else:
            self._do("INSERT INTO signoffs(person,style) VALUES(?,?) ON CONFLICT(person) DO UPDATE SET style=excluded.style", person, style)
        return True

    def stop_signoff(self, person: int, stop: bool) -> None:
        if stop:
            self._do("INSERT INTO signoffs(person,style,stopped) VALUES(?,'',1) ON CONFLICT(person) DO UPDATE SET stopped=1", person)
        else:
            self._do("DELETE FROM signoffs WHERE person=? AND style=''", person)
            self._do("UPDATE signoffs SET stopped=0 WHERE person=?", person)

    # Housekeeping ----------------------------------------------------------------
    def tidy(self) -> int:
        """Fold facts that say the same thing into the newest one. The older wording is archived with it, not deleted. Returns how many were folded in."""
        start = (self._one("SELECT value FROM progress WHERE name='tidied'") or (0,))[0]
        rows = self._all("SELECT id,person,text,open,place,guild FROM facts WHERE id>? AND ended IS NULL AND filed=2 ORDER BY id LIMIT ?", start, TIDY_AT_ONCE)
        folded = 0
        for ident, person, text, open, place, guild in rows:
            with self.lock, self.db:
                vector = self.index.meaning_of(FACT, ident)
                for hit in self.index.search(person, None, text, vector, (FACT,)):
                    if hit.meaning > 0.93 and hit.ident < ident:
                        old = self.db.execute("SELECT text,open,place,seen,guild FROM facts WHERE id=? AND ended IS NULL", (hit.ident,)).fetchone()
                        if old and bool(old[1]) == bool(open) and (open or old[2] == place) and old[4] == guild and telling(old[0]) == telling(text):
                            self._unfile(FACT, hit.ident)
                            self.db.execute("UPDATE facts SET ended=?, merged=? WHERE id=?", (time.time(), ident, hit.ident))
                            self.db.execute("UPDATE facts SET seen=seen+?, weight=MAX(weight,(SELECT weight FROM facts WHERE id=?)) WHERE id=?", (old[3], hit.ident, ident))
                            folded += 1
                self.db.execute("INSERT INTO progress VALUES('tidied',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value", (ident,))
        return folded

    def use(self, what: str, count: int = 1) -> None:
        """Count requests against today's allowance. The day changes at midnight UTC, as OpenRouter's does."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM allowance WHERE day<date('now')")
            self.db.execute("INSERT INTO allowance VALUES(date('now'),?,?) ON CONFLICT(day,what) DO UPDATE SET used=used+excluded.used", (what, count))

    def used_today(self) -> dict[str, int]:
        return dict(self._all("SELECT what,used FROM allowance WHERE day=date('now')"))

    # Who wrote what ---------------------------------------------------------------
    def add_route(self, messages: list[int], place: int, went: str, why: str, model: str = "", fallback: str = "", retried: str = "", seconds: float = 0, total: float = 0, requests: int = 0, about: bool = False, searches: int = 0) -> None:
        """One row for each Discord message, so that a long answer can be asked about by any of its parts. Only part 0 is counted."""
        with self.lock, self.db:
            for part, message in enumerate(messages):
                self.db.execute("INSERT OR REPLACE INTO routes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (message, place, time.time(), went, why, model, fallback, retried, seconds, total, requests, searches, int(about), part))

    def route(self, message: int = 0, place: int = 0) -> tuple | None:
        """(went, why, model, fallback, retried, seconds, total, requests, searches) for that message, or for the last answer in that channel that wasn't itself about this."""
        sql = "SELECT went,why,model,fallback,retried,seconds,total,requests,searches FROM routes "
        return self._one(sql + "WHERE message=?", message) if message else self._one(sql + "WHERE place=? AND about=0 ORDER BY message DESC LIMIT 1", place)

    def routed(self, days: float = 7) -> list[tuple]:
        """The same with when it was, for each answer, newest first."""
        return self._all("SELECT went,why,model,fallback,retried,seconds,total,requests,created,searches FROM routes WHERE part=0 AND about=0 AND created>? ORDER BY created DESC", time.time() - days * 86400)

    def forget_routes(self, days: float = 30) -> None:
        self._do("DELETE FROM routes WHERE created<?", time.time() - days * 86400)

    def timed(self, kind: str, ms: float) -> None:
        self._do("INSERT INTO timings VALUES(date('now'),?,1,?,?) ON CONFLICT(day,kind) DO UPDATE SET count=count+1, ms=ms+excluded.ms, worst=MAX(worst,excluded.worst)", kind, int(ms), int(ms))

    def timings(self, days: int = 7) -> list[tuple[str, int, float, float]]:
        """(kind, answers, average seconds, slowest) over the last few days."""
        return [(k, c, m / c / 1000, w / 1000) for k, c, m, w in self._all("SELECT kind,sum(count),sum(ms),max(worst) FROM timings WHERE day>=date('now',?) GROUP BY kind ORDER BY 2 DESC", f"-{days} days")]

    def healthy(self) -> str:
        """'' if the database file is sound, or what's wrong with it."""
        found = self._one("PRAGMA quick_check(1)")[0]
        return "" if found == "ok" else str(found)[:200]

    def storage(self) -> dict[str, int]:
        """Totals for everybody together, and the space they take. Nothing here says anything about anyone."""
        counts = {name: self._one(sql)[0] for name, sql in (
            ("facts", "SELECT count(*) FROM facts WHERE ended IS NULL"), ("archived", "SELECT count(*) FROM facts WHERE ended IS NOT NULL"), ("events", "SELECT count(*) FROM events"),
            ("conversations", "SELECT count(*) FROM episodes"), ("plans", "SELECT count(*) FROM plans WHERE told<4 AND ends>CAST(strftime('%s','now') AS INTEGER)"), ("jokes", "SELECT count(*) FROM jokes"), ("people", "SELECT count(DISTINCT person) FROM facts"))}
        counts["used"], counts["free"] = room(self.path)
        counts["backups"] = sum(f.stat().st_size for f in (self.path.parent / "backups").glob("*.db"))
        return counts
