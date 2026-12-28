"""What the captain can look up: live weather, airports, your manuals, the web, and flight maths."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from . import VERSION, aero, codes
from .config import Settings
from .library import Library
from .people import People
from .providers import PROVIDER_GROQ_URL, Brain

log = logging.getLogger(__name__)

# The US Aviation Weather Center covers the whole world. It has used both of these addresses.
WEATHER_BASES = ("https://aviationweather.gov/api/data", "https://aviationweather.gov/api/site")
AGENT = f"CaptainDiscordBot/{VERSION} (private flight simulation group)"
ICAO = re.compile(r"[A-Z][A-Z0-9]{3}")
LIKELY_REGION = re.compile(r"E[BDEFGHIKNPSTVY]|L[BCDEFGHIKLMOPQRSTUWXYZ]|K[A-Z]|O[BEIJKLMOPRTY]|C[YZ]|V[AHIOTVY]|Y[BMPS]|G[CM]|BI|FA|RJ|Z[BGS]")
WEATHER_WORD = re.compile(r"\b(?:metars?|tafs?|weather|wx|winds?|crosswinds?|qnh|altimeter|vis(?:ibility)?|clouds?|ceiling|"
                          r"fog|atis|runways?|conditions|temperature|landing at|departing)\b", re.I)
NOT_AIRPORTS = set("""ABLE ALSO APPR AREA ATIS AUTO BACK BEEN BEST CALM CDUS COLD COME CREW DATA DAVE DEEP DOES DONE DOWN ECAM EACH EVEN
FAST FEEL FLAP FLCH FMGC FUEL FULL GEAR GIVE GOES GOOD HARD HAVE HEAD HEAR HELP HERE HIGH HOLD INTO JUST KEEP KNOW LAND LAST LATE LEFT LIKE
LIVE LNAV LOOK LOUD MADE MAKE MANY MATE MCDU MEAN MORE MOST MUCH MSFS NAVS NEAR NEED NEXT NICE NONE ONLY OPEN OVER PART PLAN PLUS PMDG RAIN
REAL RNAV RUNS SAFE SAME SAYS SHOW SIDE SNOW SOME SOON STAY STOP SURE TAFS TAKE TCAS TELL TEMP THAN THAT THEM THEN THEY THIS TILL TIME TOGA
TOLD TURN UPON VERY VNAV WAIT WANT WELL WENT WERE WHAT WHEN WILL WIND WITH WORK YEAH YOUR ZERO""".split())


@dataclass
class Sources:
    """Everything looked up for one answer, numbered so the captain can cite it."""
    names: list[str] = field(default_factory=list)
    calculated: bool = False
    web_failed: bool = False
    wanted: list[str] = field(default_factory=list)     # looked up for this question, not just offered in case
    speaker: int = 0                                    # Discord ID, set by the program and never by the model
    remembered: list[str] = field(default_factory=list)

    def add(self, name: str, wanted: bool = True) -> str:
        if name not in self.names:
            self.names.append(name)
        if wanted and name not in self.wanted:
            self.wanted.append(name)
        return f"S{self.names.index(name) + 1}"


def _function(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties, "required": required}}}


_TEXT, _NUM = {"type": "string"}, {"type": "number"}
TOOLS = [
    _function("airport_weather", "Live METAR, TAF, runways and the wind on every runway, for 1-4 airports worldwide. "
              "Never state current weather without this.",
              {"icao_codes": {"type": "array", "items": _TEXT, "description": "e.g. EGLL"}}, ["icao_codes"]),
    _function("search_manuals", "Search the group's own aircraft manuals and notes. Try this for limits, procedures and system logic.",
              {"query": {"type": "string", "description": "key words, e.g. A320 pack fault reset"}}, ["query"]),
    _function("web_search", "Search the web. Use for add-on bugs and updates, sim settings, regulations, accidents, news, "
              "and any exact figure you can't find in the manuals.",
              {"query": _TEXT}, ["query"]),
    _function("route_distance", "Great circle distance and initial track between two airports.",
              {"from_icao": _TEXT, "to_icao": _TEXT}, ["from_icao", "to_icao"]),
    _function("code", "Encode or decode text exactly: binary, hex, octal, Base32/58/64/85, Morse, NATO phonetic, URL, HTML, Unicode, ROT13, Caesar, "
              "Atbash, Vigenere, JWT. Never do these yourself.",
              {"action": {"type": "string", "enum": ["encode", "decode"]}, "kind": _TEXT, "text": _TEXT, "key": _TEXT}, ["action", "text"]),
    _function("memory", "Remember or forget one lasting fact about the person you are answering, in the third person, "
              "e.g. 'flies the Fenix A320 in MSFS'. Never passwords, addresses, health, money, or anything about someone else.",
              {"action": {"type": "string", "enum": ["remember", "forget"]}, "fact": _TEXT}, ["action", "fact"]),
    _function("flight_math",
              "Exact calculations. Always use it for sums. Inputs by operation: "
              "wind(wind_direction, wind_speed, runway_heading, gust) kt; descent(from_altitude, to_altitude, groundspeed, angle=3) ft/kt; "
              "density_altitude(elevation ft, qnh, temperature C); speeds(altitude ft, one of cas/mach/tas, isa_deviation or temperature C); "
              "cold_correction(height ft above airfield, temperature C, elevation ft); convert(value, from_unit, to_unit); "
              "arithmetic(expression).",
              {"operation": {"type": "string", "enum": list(aero.OPERATIONS)},
               "inputs": {"type": "object", "description": "the named inputs for that operation"}}, ["operation", "inputs"]),
]


def _age(iso: str) -> str:
    try:
        then = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return ""
    minutes = (dt.datetime.now(dt.timezone.utc) - then).total_seconds() / 60
    if minutes < 100:
        return ""
    return f" WARNING: this report is {minutes / 60:.0f} hours old."


def runway_winds(metar: dict, airport: dict) -> list[str]:
    """METAR wind and this service's runway alignments are both true, so the components are exact."""
    direction, speed, gust = metar.get("wdir"), metar.get("wspd"), metar.get("wgst")
    if not isinstance(direction, (int, float)) or not isinstance(speed, (int, float)) or not speed:
        return []
    lines = []
    for runway in airport.get("runways") or []:
        ends = str(runway.get("id", "")).split("/")
        try:
            alignment = float(runway.get("alignment"))
        except (TypeError, ValueError):
            continue
        if len(ends) != 2 or not re.match(r"\d", ends[0]):
            continue
        number = int(re.match(r"\d+", ends[0])[0]) * 10
        # The alignment belongs to whichever end it is closer to. Work out the first end's.
        if abs((alignment - number + 180) % 360 - 180) > 90:
            alignment = (alignment + 180) % 360
        for name, heading in ((ends[0], alignment), (ends[1], (alignment + 180) % 360)):
            text = aero.wind(direction, speed, heading, gust)
            text = text.split(": ", 1)[1].split(" (METAR", 1)[0]
            text = re.sub(r"\d+\.\d", lambda m: str(round(float(m[0]))), text)      # whole knots, rounded here and not by the model
            lines.append((("TAILWIND" in text.split(".")[0]), f"RWY {name}: {text}"))
    return [line for _, line in sorted(lines, key=lambda item: item[0])]


class Toolbox:
    def __init__(self, session: aiohttp.ClientSession, settings: Settings, library: Library, brain: Brain, people: People):
        self.session, self.settings, self.library, self.brain, self.people = session, settings, library, brain, people
        self.cache: dict[tuple, tuple[float, Any]] = {}
        self.weather_base = 0

    # Fetching ----------------------------------------------------------------
    async def _cached(self, key: tuple, seconds: float, fetch):
        now = time.monotonic()
        if key in self.cache and self.cache[key][0] > now:
            return self.cache[key][1]
        value = await fetch()
        if len(self.cache) > 300:
            self.cache = {k: v for k, v in self.cache.items() if v[0] > now}
        self.cache[key] = (now + seconds, value)
        return value

    async def _aviation(self, product: str, codes: tuple[str, ...], seconds: float) -> list[dict]:
        async def fetch():
            problem = "no answer"
            for step in range(len(WEATHER_BASES)):
                index = (self.weather_base + step) % len(WEATHER_BASES)
                try:
                    async with self.session.get(
                            f"{WEATHER_BASES[index]}/{product}", params={"ids": ",".join(codes), "format": "json"},
                            headers={"User-Agent": AGENT}, timeout=aiohttp.ClientTimeout(total=12)) as response:
                        if response.status == 204:
                            return []
                        if response.status == 200:
                            text = await response.text()
                            data = json.loads(text) if text.strip() else []
                            self.weather_base = index
                            return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []
                        problem = f"error {response.status}"
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                    problem = type(error).__name__
            raise LookupError(problem)
        return await self._cached((product, codes), seconds, fetch)

    async def airports(self, codes: list[str]) -> dict[str, dict[str, dict]]:
        """{'EGLL': {'metar': {...}, 'taf': {...}, 'airport': {...}}} for codes that exist."""
        wanted = tuple(dict.fromkeys(codes))
        metars, tafs, fields = await asyncio.gather(
            self._aviation("metar", wanted, 240), self._aviation("taf", wanted, 900),
            self._aviation("airport", wanted, 86400), return_exceptions=True)
        if isinstance(metars, BaseException):
            raise LookupError(str(metars))
        found: dict[str, dict[str, dict]] = {}
        for kind, items in (("metar", metars), ("taf", tafs), ("airport", fields)):
            if isinstance(items, BaseException):
                continue
            for item in items:
                code = str(item.get("icaoId", "")).upper()
                if code in wanted:
                    found.setdefault(code, {}).setdefault(kind, item)
        return found

    # Tools -------------------------------------------------------------------
    async def airport_weather(self, sources: Sources, icao_codes=None, only_found: bool = False) -> str:
        if isinstance(icao_codes, str):
            icao_codes = re.split(r"[\s,]+", icao_codes)
        codes = [c for c in (str(c).strip().upper() for c in icao_codes or []) if ICAO.fullmatch(c)][:4]
        if not codes:
            return "Error: give four-letter ICAO codes such as EGLL."
        try:
            found = await self.airports(codes)
            if only_found:
                codes = [c for c in codes if found.get(c, {}).get("metar") or found.get(c, {}).get("taf")]
                if not codes:
                    return ""
        except LookupError as error:
            return f"Error: the weather service didn't respond ({error}). Say live weather is unavailable, and don't guess it."
        parts = []
        for code in codes:
            data = found.get(code)
            if not data:
                parts.append(f"{code}: no such airport in the weather service, or it doesn't report.")
                continue
            metar, taf, airport = data.get("metar"), data.get("taf"), data.get("airport") or {}
            tag = sources.add(f"{code} weather" + (f" {str(metar.get('reportTime', ''))[11:16]}Z" if metar else "")
                              + " (aviationweather.gov)")
            name = (metar or taf or airport).get("name", "")
            lines = [f"[{tag}] {code} {name}"]
            if metar:
                lines.append(f"{metar.get('rawOb', '')}{_age(metar.get('reportTime', ''))}")
            else:
                lines.append("No current METAR.")
            lines.append(taf.get("rawTAF", "") if taf else "No TAF available.")
            if airport.get("runways"):
                lines.append("Runways: " + "; ".join(
                    f"{r.get('id')} {str(r.get('dimension', '')).split('x')[0]} ft" for r in airport["runways"][:8])
                    + f". Elevation {round(float(airport.get('elev') or 0) / 0.3048)} ft.")
                if metar:
                    lines += runway_winds(metar, airport)[:10]
                lines.append("(This does not say which runway is in use.)")
            parts.append("\n".join(line for line in lines if line))
        return "\n\n".join(parts)

    async def search_manuals(self, sources: Sources, query=None) -> str:
        found = await asyncio.to_thread(self.library.search, str(query or ""), 4)
        if not found:
            return "Nothing in the group's manuals or notes about that."
        return self.show_passages(found, sources)

    @staticmethod
    def show_passages(found, sources: Sources, wanted: bool = True) -> str:
        return "\n\n".join(f"[{sources.add(p.source, wanted)}] {p.source}\n{p.text}" for p in found)

    async def web_search(self, sources: Sources, query=None) -> str:
        query = re.sub(r"\s+", " ", str(query or "")).strip()[:300]
        if not query:
            return "Error: query is required."
        for search in ([self._tavily] if self.settings.tavily_key else []) + ([self._groq_search] if self.settings.groq_key else []):
            try:
                results = await self._cached(("web", search.__name__, query.lower()), 3600, lambda s=search: s(query))
            except (LookupError, aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                log.warning("Web search failed: %s", error)
                continue
            if results:
                return "\n\n".join(f"[{sources.add(url)}] {title}\n{text}" for title, url, text in results)
        sources.web_failed = True
        return "Error: web search isn't available right now. Say what you couldn't check, and don't invent it."

    async def _tavily(self, query: str) -> list[tuple[str, str, str]]:
        async with self.session.post(
                "https://api.tavily.com/search", headers={"Authorization": f"Bearer {self.settings.tavily_key}"},
                json={"query": query, "max_results": 4, "search_depth": "basic"},
                timeout=aiohttp.ClientTimeout(total=20)) as response:
            if response.status != 200:
                raise LookupError(f"Tavily error {response.status}")
            data = await response.json(content_type=None)
        return [(str(r.get("title") or "")[:120], str(r["url"]), str(r.get("content") or "")[:900])
                for r in data.get("results") or [] if str(r.get("url", "")).startswith("http")][:4]

    async def _groq_search(self, query: str) -> list[tuple[str, str, str]]:
        """Groq's own browser. No extra key needed, but it uses up the free AI allowance faster."""
        payload = {
            "model": "openai/gpt-oss-20b", "reasoning_effort": "low", "max_completion_tokens": 2048,
            "tools": [{"type": "browser_search"}], "tool_choice": "required",
            "messages": [{"role": "user", "content": "Search the web and report only what the pages say, in under 200 words. "
                          f"Write the full https address of each page you used. Question: {query}"}]}
        async with self.session.post(PROVIDER_GROQ_URL, json=payload, timeout=aiohttp.ClientTimeout(total=60),
                                     headers={"Authorization": f"Bearer {self.settings.groq_key}"}) as response:
            if response.status != 200:
                raise LookupError(f"Groq search error {response.status}")
            data = await response.json(content_type=None)
        try:
            text = re.sub(r"【[^】]*】", "", data["choices"][0]["message"].get("content") or "").strip()
        except (KeyError, IndexError, TypeError, AttributeError):
            raise LookupError("unreadable search answer") from None
        address = re.search(r"https?://[^\s)>\]\"'*|]+", text)
        if not address:
            raise LookupError("the search gave no web address, so it can't be checked")
        return [("Web search summary", address[0].rstrip(".,;"), text[:2200])]

    async def route_distance(self, sources: Sources, from_icao=None, to_icao=None) -> str:
        codes = [str(c or "").strip().upper() for c in (from_icao, to_icao)]
        if not all(ICAO.fullmatch(c) for c in codes):
            return "Error: give two four-letter ICAO codes."
        try:
            fields = {str(a.get("icaoId")): a for a in await self._aviation("airport", tuple(codes), 86400)}
            a, b = (fields[c] for c in codes)
            distance, track = aero.great_circle(float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"]))
        except (LookupError, KeyError, TypeError, ValueError):
            return "Error: couldn't find both airports."
        sources.calculated = True
        return f"{codes[0]} to {codes[1]}: {distance:,.0f} nm great circle, initial track {track:03.0f} true. A filed route is longer."

    async def code(self, sources: Sources, action=None, text=None, kind=None, key=None) -> str:
        chosen = codes.find(kind) if kind else None
        if action == "encode":
            return codes.encode(chosen, str(text or ""), str(key or "")) if chosen else "Error: say which kind."
        if chosen:
            return codes.decode(chosen, str(text or ""), str(key or ""))
        return codes.answer("decode this: " + str(text or "")) or "That doesn't look like any code I know."

    async def memory(self, sources: Sources, action=None, fact=None) -> str:
        if not sources.speaker:
            return "Error: memory isn't available here."
        if action == "forget":
            gone = await asyncio.to_thread(self.people.forget, sources.speaker, str(fact or ""))
            return f"Forgot {gone} thing(s)." if gone else "Nothing saved matched that. They can see and clear everything with /memory."
        try:
            saved = await asyncio.to_thread(self.people.remember, sources.speaker, fact)
        except ValueError as error:
            return f"Not saved: {error}."
        if saved:
            sources.remembered.append(saved)
        return "Saved." if saved else "Already known."

    async def flight_math(self, sources: Sources, operation=None, inputs=None, **loose) -> str:
        run = aero.OPERATIONS.get(str(operation))
        if not run:
            return "Error: operation must be one of " + ", ".join(aero.OPERATIONS)
        if isinstance(inputs, str):
            try:
                inputs = json.loads(inputs)
            except ValueError:
                inputs = {"expression": inputs}
        values = {**loose, **(inputs if isinstance(inputs, dict) else {})}
        try:
            result = run(**values)
        except TypeError:
            names = run.__code__.co_varnames[:run.__code__.co_argcount]
            return f"Error: {operation} takes only these inputs: {', '.join(names)}"
        except aero.BadInput as error:
            return f"Error: {error}"
        sources.calculated = True
        return result

    async def run(self, name: str, arguments: str, sources: Sources) -> str:
        tool = {f["function"]["name"]: getattr(self, f["function"]["name"]) for f in TOOLS}.get(name)
        if not tool:
            return "Error: there is no such tool."
        try:
            values = json.loads(arguments or "{}")
            if not isinstance(values, dict):
                raise ValueError
        except ValueError:
            return "Error: the inputs weren't valid JSON."
        try:
            return (await tool(sources, **values))[:7000]
        except TypeError:
            return "Error: those inputs don't match the tool."
        except Exception:
            log.exception("Tool %s failed", name)
            return "Error: that lookup failed. Say so, and don't invent the result."


def airports_mentioned(text: str) -> list[str]:
    """Likely airport codes in a message about weather or runways, so they can be fetched up front.

    A wrong guess costs one small request and is dropped if no such airport exists.
    """
    if not WEATHER_WORD.search(text):
        return []
    shouting = text.upper() == text and len(text.split()) > 3
    codes: list[str] = []
    for word in re.findall(r"\b[A-Za-z][A-Za-z0-9]{3}\b", text):
        code = word.upper()
        likely = (word.isupper() and not shouting) or LIKELY_REGION.match(code)
        if likely and code not in NOT_AIRPORTS and code not in codes:
            codes.append(code)
    return codes[:4]
