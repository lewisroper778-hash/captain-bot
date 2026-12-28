"""Years of memories on a small server: still quick, still light, and still finding the right thing. Bigger runs with real sentences are described in the README."""
import random
import sqlite3
import time

import pytest

from captain.index import EVENT, FACT, OLD
from captain.people import People

YEAR = 365 * 86400


def direction(dice, size=96):
    vector = [dice.gauss(0, 1) for _ in range(size)]
    length = sum(v * v for v in vector) ** 0.5
    return tuple(v / length for v in vector)


def fill(people, count, person=1, dice=random.Random(5)):
    """Straight into the tables, as saving them one at a time would take the test minutes."""
    now = time.time()
    with people.lock, people.db:
        for n in range(count):
            text = f"owns gadget{dice.randrange(10 ** 9)} from shop{dice.randrange(900)} in town{dice.randrange(300)}"
            ident = people.db.execute("INSERT INTO facts(person,created,text,key,weight) VALUES(?,?,?,?,?)", (person, now - dice.random() * 8 * YEAR, text, text, dice.randint(1, 5))).lastrowid
            people._file(FACT, ident, direction(dice))


@pytest.mark.parametrize("count, limit", [(10_000, 0.5), (100_000, 2.0)])
def test_a_memory_from_years_ago_is_found_among_thousands(tmp_path, count, limit):
    people, dice = People(tmp_path / "c.db"), random.Random(1)
    fill(people, count)
    meaning = direction(dice)
    people.remember(1, "once met Concorde's chief test pilot at an air show", vector=meaning)
    people.remember(2, "once met Concorde's chief test pilot at an air show too", vector=meaning)
    people.db.execute("UPDATE facts SET created=? WHERE text LIKE '%Concorde%'", (time.time() - 9 * YEAR,))
    people.db.commit()
    close = tuple(0.8 * a + 0.6 * b for a, b in zip(meaning, direction(dice)))
    began = time.perf_counter()
    by_meaning = people.recall(1, 9, 5, "zzz", close)
    by_words = people.recall(1, 9, 5, "that Concorde bloke", None)
    took = time.perf_counter() - began
    assert by_meaning[0].text == by_words[0].text == "once met Concorde's chief test pilot at an air show"
    assert took < limit * 2, took                                   # generous, because test machines vary. It takes about a tenth of this
    assert people.count(1) == count + 1 and people.storage()["facts"] == count + 2
    people.remember(1, "is a brand new fact", vector=direction(dice))
    assert people.tidy() == 0 and people.count(1) == count + 2      # nothing is thrown away to make room
    again = People(people.path)
    assert again.recall(1, 9, 5, "that Concorde bloke")[0].text.startswith("once met") and again.recall(2, 9, 5, "that Concorde bloke")[0].text.endswith("too")


def test_one_persons_mountain_does_not_slow_or_reach_anyone_else(tmp_path):
    people = People(tmp_path / "c.db")
    fill(people, 20_000)
    people.remember(2, "owns gadget7", vector=direction(random.Random(2)))
    began = time.perf_counter()
    for _ in range(50):
        found = people.recall(2, 9, 5, "gadget7 from shop5 in town9", direction(random.Random(2)))
    assert [m.text for m in found] == ["owns gadget7"] and time.perf_counter() - began < 1


def test_searching_never_reads_a_whole_table(tmp_path):
    """Each search has to go in through an index, by owner."""
    people = People(tmp_path / "c.db")
    for sql in ("SELECT kind,ident FROM terms WHERE owner=1 AND term='x' AND kind IN (0,1)", "SELECT kind,ident FROM prints WHERE owner=1 AND kind IN (0,1)", "SELECT 1 FROM facts WHERE person=1 AND key='x' AND ended IS NULL",
                "SELECT id FROM facts WHERE filed<2 LIMIT 5", "SELECT 1 FROM events WHERE person=1 AND key='x'", "SELECT e.id FROM episode_people p JOIN episodes e ON p.episode=e.id WHERE p.person=1"):
        plan = str(sqlite3.connect(people.path).execute("EXPLAIN QUERY PLAN " + sql).fetchall())
        assert "SCAN" not in plan or "USING" in plan, (sql, plan)


def test_a_full_disk_never_costs_a_memory(tmp_path, monkeypatch):
    from captain import database
    people = People(tmp_path / "c.db")
    people.remember(1, "flies the A320")
    for day in range(1, 5):
        (tmp_path / "backups").mkdir(exist_ok=True)
        (tmp_path / "backups" / f"captain-2020-01-0{day}.db").touch()
    monkeypatch.setattr(database.shutil, "disk_usage", lambda _: type("Disk", (), {"free": 1000}))
    assert database.nightly(people.path) is None and len(list((tmp_path / "backups").glob("captain-2020*"))) == 1 and people.count(1) == 1


def test_archived_facts_answer_what_things_used_to_be(tmp_path):
    people = People(tmp_path / "c.db")
    for n in range(30):
        people.remember(1, f"home airport is ZZ{chr(65 + n % 26)}{n}")
    assert people.count(1) == 1 and people.totals(1)["archived"] == 29
    old = people.recall(1, 9, 5, "my home airport before", past=True, limit=40)
    assert sum(m.kind == OLD for m in old) >= 20 and not any(m.kind == EVENT for m in old)
