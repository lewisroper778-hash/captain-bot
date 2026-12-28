"""What Dave remembers about people, conversations and in-jokes. It all stays in one file on the home server.

Everything is kept by Discord ID, so a changed nickname doesn't matter and nobody can be mistaken for anyone else.
Something said in a private channel is only ever used in that channel.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from array import array
from dataclasses import dataclass
from pathlib import Path

from .character import about_dave
from .database import upgrade

MOST = 60
LONGEST = 160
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


class NotSaved(ValueError):
    """The message says why, for the person."""


@dataclass(frozen=True)
class Fact:
    id: int
    text: str
    open: bool
    slot: str = ""
    vector: tuple[float, ...] | None = None
    place: int = 0


@dataclass(frozen=True)
class Episode:
    id: int
    when: float
    summary: str
    unfinished: str = ""
    vector: tuple[float, ...] | None = None


@dataclass
class Manners:
    """How somebody likes to be spoken to, and what they've allowed."""
    told: bool = False
    cloud: bool = False
    hinted: float = 0
    banter: bool = True
    clean: bool = False
    length: str = ""


def pack(vector) -> bytes | None:
    return array("f", vector).tobytes() if vector else None


def unpack(blob: bytes | None) -> tuple[float, ...] | None:
    if not blob:
        return None
    values = array("f")
    values.frombytes(blob)
    return tuple(values)


def slot_of(text: str) -> str:
    for table in (ONE, MANY):
        for slot, pattern in table.items():
            if re.search(pattern, text, re.I):
                return slot
    return ""


def words(text: str) -> set[str]:
    dull = {"the", "and", "his", "her", "their", "that", "with", "for", "has", "have", "likes", "uses", "about", "what", "this", "from", "they", "them", "are", "was", "you", "your", "does", "did",
            "dave", "why", "how", "when", "where", "who", "won", "can", "my", "is", "it", "to", "of", "on", "in", "at", "an", "and", "but", "not", "got", "get", "had", "again", "been", "just", "its", "me"}
    return {w[:6] for w in re.findall(r"[a-z][a-z0-9]+|\d+[a-z0-9]*", text.lower()) if w not in dull}


def plain(text: str) -> list[str]:
    return [w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in ("the", "a", "an")]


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
        with self.db:                       # facts from before 1.5.0 don't say what they're about yet, so nothing could replace them
            older = [(slot_of(text), ident) for ident, text in self.db.execute("SELECT id,text FROM facts WHERE slot=''")]
            self.db.executemany("UPDATE facts SET slot=? WHERE id=?", [row for row in older if row[0]])

    def _one(self, sql: str, *values):
        with self.lock:
            return self.db.execute(sql, values).fetchone()

    def _all(self, sql: str, *values) -> list:
        with self.lock:
            return list(self.db.execute(sql, values))

    def _do(self, sql: str, *values) -> int:
        with self.lock, self.db:
            return self.db.execute(sql, values).rowcount

    # Facts -------------------------------------------------------------------
    def facts(self, person: int, place: int | None = None) -> list[Fact]:
        """What's true now. With `place`, only what may be used in that channel."""
        rows = self._all("SELECT id,text,open,slot,vector,place FROM facts WHERE person=? AND ended IS NULL ORDER BY id", person)
        return [Fact(i, t, bool(o), s, unpack(v), where) for i, t, o, s, v, where in rows if place is None or o or where == place]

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
        if about_dave(text):
            raise NotSaved("Dave's own story can't be changed from chat")
        if SENSITIVE.search(text) and SOMEONE_ELSE.match(text):
            raise NotSaved("I only keep that sort of thing when people tell me it about themselves")
        return text

    def remember(self, person: int, text: str, *, asked: bool = False, weight: int = 3, place: int = 0, open: bool = True, vector=None) -> str:
        """Returns the fact as saved, or '' if it was already known. Something newer replaces what it contradicts."""
        text = self.allowed(person, text, asked)
        slot, now = slot_of(text), time.time()
        with self.lock, self.db:
            known = self.facts(person)
            for fact in known:
                same = plain(fact.text) == plain(text)
                close = vector and fact.vector and cosine(vector, fact.vector) > 0.95 and telling(fact.text) == telling(text) and words(text) <= words(fact.text)
                usable = fact.open or fact.place == place or same and open
                if (same or close) and usable:
                    # Hearing it again makes it matter more. If it was private and they now say exactly that in the open, it's no longer private.
                    self.db.execute("UPDATE facts SET seen=seen+1, open=MAX(open,?) WHERE id=?", (int(open and same), fact.id))
                    return ""
            for fact in known:
                if slot and fact.slot == slot and plain(fact.text) != plain(text) and (slot in ONE or CHANGED.search(text) and not ALSO.search(text)):
                    self.db.execute("UPDATE facts SET ended=? WHERE id=?", (now, fact.id))
            if len(known) >= MOST:
                self.db.execute("DELETE FROM facts WHERE id=(SELECT id FROM facts WHERE person=? AND ended IS NULL ORDER BY weight+MIN(seen,5), id LIMIT 1)", (person,))
            self.db.execute("INSERT INTO facts(person,created,text,slot,weight,place,open,vector) VALUES(?,?,?,?,?,?,?,?)",
                            (person, now, text, slot, max(1, min(5, int(weight))), place, int(open), pack(vector)))
        return text

    def link(self, person: int, text: str, other: int) -> None:
        """Let somebody who is named in another person's fact see it and delete it."""
        self._do("INSERT OR IGNORE INTO linked SELECT id,? FROM facts WHERE person=? AND text=? AND ended IS NULL", other, person, text)

    def said_about(self, person: int) -> list[tuple[int, int, str]]:
        """(fact id, who said it, what) for things other people have said that name this person."""
        return self._all("SELECT f.id,f.person,f.text FROM facts f JOIN linked l ON l.fact=f.id WHERE l.person=? AND f.ended IS NULL ORDER BY f.id", person)

    def unlink(self, person: int, fact: int) -> bool:
        """Delete someone else's fact because it is about you."""
        return bool(self._do("DELETE FROM facts WHERE id=? AND id IN (SELECT fact FROM linked WHERE person=?)", fact, person))

    def correct(self, person: int, ident: int, text: str) -> str | None:
        """The person's own correction of one of their own facts."""
        text = self.allowed(person, text, asked=True)
        changed = self._do("UPDATE facts SET text=?, slot=?, vector=NULL, seen=seen+1 WHERE person=? AND id=? AND ended IS NULL", text, slot_of(text), person, ident)
        return text if changed else None

    def forget(self, person: int, about: str | None = None, ident: int | None = None) -> int:
        """Forget one thing, whatever matches `about`, or everything. Only ever this person's own, and older versions go too."""
        with self.lock, self.db:
            if ident is None and about is None:
                gone = self.db.execute("DELETE FROM facts WHERE person=?", (person,)).rowcount
                for table, link, key in (("episodes", "episode_people", "episode"), ("jokes", "joke_people", "joke")):
                    ids = [row[0] for row in self.db.execute(f"SELECT {key} FROM {link} WHERE person=?", (person,))]
                    self.db.executemany(f"DELETE FROM {table} WHERE id=?", [(i,) for i in ids])
                    self.db.executemany(f"DELETE FROM {link} WHERE {key}=?", [(i,) for i in ids])
                    gone += len(ids)
                self.db.execute("DELETE FROM corrections WHERE person=?", (person,))
                gone += self.db.execute("DELETE FROM facts WHERE id IN (SELECT fact FROM linked WHERE person=?)", (person,)).rowcount
                self.db.execute("DELETE FROM linked WHERE person=? OR fact NOT IN (SELECT id FROM facts)", (person,))
                return gone
            wanted = {w for w in words(about or "") if len(w) > 2 and w not in {"said", "forget", "thing", "everyt"}}
            chosen = [f for f in self.facts(person) if f.id == ident or wanted and len(wanted & words(f"{f.text} {f.slot}")) >= max(1, (len(wanted) + 1) // 2)]
            for fact in chosen:
                self.db.execute("DELETE FROM facts WHERE person=? AND (id=? OR (ended IS NOT NULL AND slot<>'' AND slot=?))", (person, fact.id, fact.slot))
            gone = len(chosen)
            if wanted:                          # and any conversation he remembers this person having about it
                mine = [(e, w) for e, w in self.db.execute("SELECT e.id,e.summary||' '||e.unfinished FROM episodes e JOIN episode_people p ON p.episode=e.id WHERE p.person=?", (person,))]
                ids = [(e,) for e, w in mine if len(wanted & words(w)) >= len(wanted)]
                self.db.executemany("DELETE FROM episodes WHERE id=?", ids)
                self.db.executemany("DELETE FROM episode_people WHERE episode=?", ids)
                gone += len(ids)
            return gone

    def without_meaning(self, limit: int = 32) -> list[tuple[str, int, str]]:
        """(table, id, text) for anything saved before its meaning could be worked out."""
        found = []
        for table, column in (("facts", "text"), ("episodes", "summary"), ("jokes", "text")):
            found += [(table, i, t) for i, t in self._all(f"SELECT id,{column} FROM {table} WHERE vector IS NULL LIMIT ?", limit)]
        return found[:limit]

    def set_meaning(self, table: str, ident: int, vector) -> None:
        assert table in ("facts", "episodes", "jokes")
        self._do(f"UPDATE {table} SET vector=? WHERE id=?", pack(vector), ident)

    # Conversations and in-jokes ----------------------------------------------
    def add_episode(self, guild: int, place: int, open: bool, people: list[int], summary: str, unfinished: str = "", vector=None) -> int:
        with self.lock, self.db:
            ident = self.db.execute("INSERT INTO episodes(guild,place,open,created,summary,unfinished,vector) VALUES(?,?,?,?,?,?,?)",
                                    (guild, place, int(open), time.time(), summary, unfinished, pack(vector))).lastrowid
            self.db.executemany("INSERT INTO episode_people VALUES(?,?)", [(ident, p) for p in set(people)])
        return ident

    def episodes(self, person: int, guild: int, place: int, limit: int = 400) -> list[Episode]:
        """Conversations this person was in and that may be mentioned here: this channel's own, or ones held in the open."""
        rows = self._all("SELECT e.id,e.created,e.summary,e.unfinished,e.vector FROM episodes e JOIN episode_people p ON p.episode=e.id "
                         "WHERE p.person=? AND e.guild=? AND (e.place=? OR e.open=1) ORDER BY e.id DESC LIMIT ?", person, guild, place, limit)
        return [Episode(i, c, s, u, unpack(v)) for i, c, s, u, v in rows]

    def cleared(self, kind: str, ident: int) -> bool:
        """Whether every single person in a shared memory has let the online model see theirs."""
        link, key = {"episode": ("episode_people", "episode"), "joke": ("joke_people", "joke")}[kind]
        return not self._one(f"SELECT 1 FROM {link} p LEFT JOIN manners m ON m.person=p.person WHERE p.{key}=? AND COALESCE(m.cloud,0)=0", ident)

    def loose_end(self, person: int, guild: int, place: int, name: str = "") -> Episode | None:
        """Something this person, and not somebody else in the chat, left unfinished in the last week that Dave hasn't asked about yet."""
        row = self._one("SELECT e.id,e.created,e.summary,e.unfinished FROM episodes e JOIN episode_people p ON p.episode=e.id WHERE p.person=? AND e.guild=? AND (e.place=? OR e.open=1) "
                        "AND e.unfinished<>'' AND e.asked=0 AND e.created BETWEEN ? AND ? AND (instr(lower(e.unfinished),lower(?)) OR (SELECT count(*) FROM episode_people x WHERE x.episode=e.id)=1) ORDER BY e.id DESC LIMIT 1",
                        person, guild, place, time.time() - 7 * 86400, time.time() - 6 * 3600, name or "\0")
        return Episode(*row) if row else None

    def asked_about(self, episode: int) -> None:
        self._do("UPDATE episodes SET asked=1 WHERE id=?", episode)

    def add_joke(self, guild: int, place: int, open: bool, people: list[int], text: str, vector=None) -> None:
        with self.lock, self.db:
            if self.db.execute("SELECT 1 FROM jokes WHERE guild=? AND lower(text)=lower(?)", (guild, text)).fetchone():
                return
            ident = self.db.execute("INSERT INTO jokes(guild,place,open,created,text,vector) VALUES(?,?,?,?,?,?)", (guild, place, int(open), time.time(), text, pack(vector))).lastrowid
            self.db.executemany("INSERT INTO joke_people VALUES(?,?)", [(ident, p) for p in set(people)])

    def jokes(self, guild: int, place: int) -> list[Fact]:
        return [Fact(i, t, bool(o), "", unpack(v)) for i, t, o, v in
                self._all("SELECT id,text,open,vector FROM jokes WHERE guild=? AND (place=? OR open=1) ORDER BY id DESC LIMIT 200", guild, place)]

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
        row = self._one("SELECT told,cloud,hinted,banter,clean,length FROM manners WHERE person=?", person)
        return Manners(bool(row[0]), bool(row[1]), row[2], bool(row[3]), bool(row[4]), row[5]) if row else Manners()

    def set_manners(self, person: int, **changes) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO manners(person) VALUES(?)", (person,))
            for name, value in changes.items():
                assert name in Manners.__dataclass_fields__
                self.db.execute(f"UPDATE manners SET {name}=? WHERE person=?", (value if isinstance(value, (str, float)) else int(value), person))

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
        """Merge facts that say the same thing, and let old trivia go. Returns how many went."""
        gone = 0
        for (person,) in self._all("SELECT DISTINCT person FROM facts"):
            kept: list[Fact] = []
            for fact in self.facts(person):
                twin = next((k for k in kept if k.open == fact.open and (plain(k.text) == plain(fact.text) or k.vector and fact.vector and cosine(k.vector, fact.vector) > 0.93 and telling(k.text) == telling(fact.text))), None)
                if twin:                                # keep the newer wording
                    self._do("UPDATE facts SET seen=seen+(SELECT seen FROM facts WHERE id=?) WHERE id=?", twin.id, fact.id)
                    self._do("DELETE FROM facts WHERE id=?", twin.id)
                    kept.remove(twin)
                    gone += 1
                kept.append(fact)
        now = time.time()
        gone += self._do("DELETE FROM facts WHERE weight<=1 AND seen=1 AND created<?", now - 90 * 86400)
        gone += self._do("DELETE FROM facts WHERE ended<?", now - 180 * 86400)
        for table, link, key in (("episodes", "episode_people", "episode"), ("jokes", "joke_people", "joke")):
            gone += self._do(f"DELETE FROM {table} WHERE id NOT IN (SELECT id FROM {table} ORDER BY id DESC LIMIT 2000)")
            self._do(f"DELETE FROM {link} WHERE {key} NOT IN (SELECT id FROM {table})")
        return gone


def cosine(a, b) -> float:
    """Both are already scaled to length 1."""
    return sum(x * y for x, y in zip(a, b)) if len(a) == len(b) else 0.0
