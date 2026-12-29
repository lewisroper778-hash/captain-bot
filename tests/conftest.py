import json
import os
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web

from captain import providers, tools
from captain.captain import Captain
from captain.config import Model, Settings
from captain.library import Library
from captain.people import People

# Taken from the live service on 28 December 2026.
METARS = {
    "EGCC": {"icaoId": "EGCC", "reportTime": "2099-12-28T01:00:00.000Z", "wdir": 270, "wspd": 19, "wgst": 30, "altim": 1015,
             "rawOb": "METAR EGCC 280050Z COR AUTO 27019G30KT 9999 BKN016 OVC025 11/08 Q1015 NOSIG", "name": "Manchester Arpt, EN, GB"},
    "KMCI": {"icaoId": "KMCI", "reportTime": "2026-01-28T01:00:00.000Z", "wdir": "VRB", "wspd": 3,
             "rawOb": "METAR KMCI 280053Z VRB03KT 10SM CLR 02/M04 A3023", "name": "Kansas City Intl, MO, US"},
}
FIELDS = {
    "EGCC": {"icaoId": "EGCC", "name": "MANCHESTER INTERNATIONAL AIRPORT", "lat": 53.3537, "lon": -2.275, "elev": 78, "runways": [
        {"id": "05R/23L", "dimension": "10007x148", "surface": "H", "alignment": 51},
        {"id": "05L/23R", "dimension": "10000x148", "surface": "H", "alignment": 52}]},
    "LEMG": {"icaoId": "LEMG", "name": "MALAGA/COSTA DEL SOL AIRPORT", "lat": 36.6749, "lon": -4.4991, "elev": 5, "runways": [
        {"id": "13/31", "dimension": "10499x148", "surface": "H", "alignment": 132}]},
}


def say(text="", calls=None):
    message = {"role": "assistant", "content": text}
    if calls:
        message["tool_calls"] = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
                                 for i, (n, a) in enumerate(calls)]
    return 200, {"choices": [{"message": message}]}, {}


class Fake:
    """Stands in for the AI service, the weather service and the search service."""

    def __init__(self):
        self.script, self.asked, self.weather_down, self.weather_hits, self.tavily = [], [], set(), [], None
        self.wiki = {}
        self.words, self.looked_up = {}, []                         # pages in the dictionary, and what was asked of it

    async def ai(self, request):
        body = await request.json()
        self.asked.append(body)
        step = self.script.pop(0)
        status, answer, headers = step(body) if callable(step) else step
        return web.json_response(answer, status=status, headers=headers)

    async def weather(self, request):
        base, product = request.match_info["base"], request.match_info["product"]
        self.weather_hits.append((base, product, request.query.get("ids")))
        if base == "wiki":
            return web.json_response(self.wiki)
        if base == "words":                                         # the dictionary
            self.looked_up.append(request.query.get("gsrsearch") or request.query.get("titles", ""))
            asked = request.query.get("titles", "").split("|") if "titles" in request.query else [t for t in self.words if set(t.lower().split()) & set(request.query["gsrsearch"].lower().split())]
            return web.json_response({"query": {"pages": [{"title": t, "revisions": [{"slots": {"main": {"content": self.words[t]}}}]} for t in asked if t in self.words]}})
        if base == "no" or base in self.weather_down:
            return web.Response(status=404)
        codes = request.query["ids"].split(",")
        table = {"metar": METARS, "airport": FIELDS}.get(product, {})
        return web.json_response([table[c] for c in codes if c in table])

    async def search(self, request):
        self.asked.append(await request.json())
        return web.json_response(self.tavily or {}, status=200 if self.tavily else 500)


@pytest.fixture
async def world(tmp_path, monkeypatch):
    fake = Fake()
    app = web.Application(client_max_size=30_000_000)
    app.router.add_post("/ai", fake.ai)
    app.router.add_post("/search", fake.search)
    app.router.add_get("/{base}/{product}", fake.weather)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    root = f"http://127.0.0.1:{runner.addresses[0][1]}"
    monkeypatch.setattr(tools, "WEATHER_BASES", (f"{root}/data", f"{root}/site"))
    monkeypatch.setattr(tools, "WIKIPEDIA", f"{root}/no/wikipedia")            # nothing in a test reaches the real internet
    monkeypatch.setattr(tools, "WIKTIONARY", f"{root}/words/api")
    monkeypatch.setattr(tools, "PROVIDER_GROQ_URL", f"{root}/ai")
    first, second = Model("groq", "openai/gpt-oss-120b", f"{root}/ai", "k"), Model("groq", "qwen/qwen3.8-27b", f"{root}/ai", "k")
    settings = Settings(discord_token="t", models=(first, second), vision_models=(second,), groq_key="k", data_dir=Path(tmp_path))
    library = Library(settings.database, settings.library_dir)
    async with aiohttp.ClientSession() as session:
        brain = providers.Brain(session, short_wait=1)
        people = People(settings.database)
        toolbox = tools.Toolbox(session, settings, library, brain, people)
        fake.people = people
        fake.settings, fake.library, fake.brain, fake.toolbox = settings, library, brain, toolbox
        fake.captain, fake.root, fake.session = Captain(settings, brain, toolbox, library), root, session
        yield fake
    await runner.cleanup()


@pytest.fixture
def world_library(tmp_path):
    return Library(tmp_path / "captain.db", tmp_path / "manuals")


# The small models that go in the finished image. CI fetches them, and so can you: see .github/workflows. Tests that need them are left out where they aren't there.
REAL_MEANING, REAL_LANGUAGE = (Path(os.environ.get(name, there)) for name, there in (("REAL_MEANING", "/tmp/meaning"), ("REAL_LANGUAGE", "/tmp/language")))
needs_meaning = pytest.mark.skipif(not (REAL_MEANING / "model.onnx").is_file(), reason="the model for meaning isn't here")
needs_language = pytest.mark.skipif(not (REAL_LANGUAGE / "codes.json").is_file(), reason="the table for languages isn't here")


@pytest.fixture(scope="session")
def meaning():
    from captain.meaning import Meaning
    return Meaning.inside(REAL_MEANING)


@pytest.fixture
def tongues(monkeypatch):
    """The real table for telling languages apart."""
    from captain import languages
    monkeypatch.setattr(languages, "TABLE", languages.Table(REAL_LANGUAGE))
    monkeypatch.setenv("MEANING_DIR", str(REAL_MEANING))
    languages._english.cache_clear()
    yield languages
    languages._english.cache_clear()
