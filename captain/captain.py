"""Turns a stretch of Discord chat into the captain's reply."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
from dataclasses import dataclass, field
from itertools import groupby

from .config import Settings
from .library import Library
from .persona import NO_SOURCE_NOTE, PROMPT
from .providers import Brain, BrainUnavailable, TooLarge
from .tools import TOOLS, Sources, Toolbox, airports_mentioned

log = logging.getLogger(__name__)

MAX_ROUNDS = 4
TAG = re.compile(r"\s*[\[【(]\s*(S\d+(?:\s*[,;&]\s*S?\d+)*)\s*[\])】]")
FIGURE = re.compile(r"\b\d[\d,.]*\s?(?:kts?|knots|ft|feet|psi|kg|lbs?|tonnes|fpm|ft/min|nm|hpa|inhg|mhz|°\s?c?|deg(?:rees)?|%|v|volts|amps|litres)(?![a-z])",
                    re.I)


@dataclass
class Line:
    """One Discord message, already cleaned up."""
    speaker: str
    text: str
    mine: bool = False


@dataclass
class Request:
    history: list[Line]
    speaker: str
    text: str
    quoted: Line | None = None
    images: list[str] = field(default_factory=list)      # data: URLs


@dataclass
class Reply:
    text: str
    footer: str = ""


class Captain:
    def __init__(self, settings: Settings, brain: Brain, toolbox: Toolbox, library: Library):
        self.settings, self.brain, self.toolbox, self.library = settings, brain, toolbox, library

    async def answer(self, name: str, request: Request) -> Reply:
        sources = Sources()
        reference = await self._look_ahead(request, sources)
        if request.images and not self.settings.vision_models:
            request.images = []
            request.text += "\n(A picture was attached, but you have no way to see pictures. Say so.)"
        models = self.settings.vision_models if request.images else self.settings.models
        problem = BrainUnavailable("That was too long for the AI service. Try a shorter question.")
        # Neighbouring online models share one attempt. A home processor gets its own, shorter one.
        for local, group in groupby(models, key=lambda model: model.local):
            chosen = tuple(group)
            for size in range(1 if local else 0, 4):
                messages = self._messages(name, request, reference, size)
                try:
                    return self._finish(name, await self._converse(chosen, messages, sources, size), sources)
                except TooLarge:
                    log.info("Request too large, trimming (step %s)", size + 1)
                except BrainUnavailable as error:
                    # Tell people about the wait for the online models, not a hiccup on the local one.
                    problem = problem if local and problem.retry_after else error
                    break
        raise problem

    async def _look_ahead(self, request: Request, sources: Sources) -> str:
        """Fetch the obvious things first. It saves a round trip, and free AI allowances are small."""
        async def weather() -> str:
            codes = airports_mentioned(request.text)
            if not codes:
                return ""
            text = await self.toolbox.airport_weather(sources, codes, only_found=True)
            return "" if text.startswith("Error") else text

        async def books() -> str:
            query = request.text + (" " + request.quoted.text if request.quoted else "")
            found = await asyncio.to_thread(self.library.search, query, 3, True)
            return self.toolbox.show_passages(found, sources) if found else ""

        parts = await asyncio.gather(weather(), books(), return_exceptions=True)
        return "\n\n".join(p for p in parts if isinstance(p, str) and p)

    def _messages(self, name: str, request: Request, reference: str, size: int) -> list[dict]:
        """`size` 0 is everything. Each step up leaves more out, for services with small limits."""
        now = dt.datetime.now(dt.timezone.utc).strftime("%A %d %B %Y, %H:%M")
        messages: list[dict] = [{"role": "system", "content": PROMPT.format(name=name, now=now)}]
        keep = (self.settings.history_messages, 6, 2, 0)[size]
        budget = (5000, 2500, 800, 0)[size]
        chosen: list[Line] = []
        for line in reversed(request.history[-keep:] if keep else []):
            text = line.text[:700]
            if budget - len(text) < 0:
                break
            budget -= len(text)
            chosen.append(Line(line.speaker, text, line.mine))
        group: list[str] = []

        def flush() -> None:
            if group:
                messages.append({"role": "user", "content": "\n".join(group)})
                group.clear()

        for line in reversed(chosen):
            if line.mine:
                flush()
                messages.append({"role": "assistant", "content": line.text})
            else:
                group.append(f"{line.speaker}: {line.text}")
        flush()
        text = f"{request.speaker}: {request.text[:(4000, 3000, 2000, 1200)[size]]}"
        if request.quoted:
            who = "you" if request.quoted.mine else request.quoted.speaker
            text = f'(replying to {who}, who said: "{request.quoted.text[:600]}")\n{text}'
        if reference:
            text += ("\n\n[Looked up automatically. Use it only if it answers the message, and ignore it otherwise.]\n"
                     + reference[:(5500, 3500, 2000, 1000)[size]])
        images = request.images[:(3, 1, 1, 1)[size]]
        content: str | list = text
        if images:
            content = [{"type": "text", "text": text}] + [{"type": "image_url", "image_url": {"url": u}} for u in images]
        messages.append({"role": "user", "content": content})
        return messages

    async def _converse(self, models, messages: list[dict], sources: Sources, size: int) -> str:
        limit = (4000, 2500, 1500, 1000)[size]
        for round_number in range(MAX_ROUNDS):
            last = round_number == MAX_ROUNDS - 1
            if last:
                messages.append({"role": "user", "content": "(Answer now with what you have. Say what you couldn't check.)"})
            message, _ = await self.brain.chat(models, messages, tools=None if last else TOOLS)
            calls = [c for c in message.get("tool_calls") or [] if isinstance(c, dict) and isinstance(c.get("function"), dict)][:4]
            if not calls:
                if message["content"]:
                    return message["content"]
                raise BrainUnavailable("The AI service sent an empty answer.")
            for index, call in enumerate(calls):
                call.setdefault("id", f"call_{round_number}_{index}")
                call["type"] = "function"
            messages.append({"role": "assistant", "content": message["content"], "tool_calls": calls})
            results = await asyncio.gather(*(self.toolbox.run(
                str(c["function"].get("name")), c["function"].get("arguments") or "{}", sources) for c in calls))
            for call, result in zip(calls, results):
                messages.append({"role": "tool", "tool_call_id": call["id"], "name": call["function"].get("name"),
                                 "content": result[:limit]})
        raise BrainUnavailable("The AI service kept looking things up without answering.")

    @staticmethod
    def _finish(name: str, text: str, sources: Sources) -> Reply:
        """Number the citations the captain really used, and list only those underneath."""
        order: list[int] = []

        def renumber(match: re.Match) -> str:
            shown = []
            for number in re.findall(r"\d+", match[1]):
                index = int(number) - 1
                if 0 <= index < len(sources.names):
                    if index not in order:
                        order.append(index)
                    shown.append(f"[{order.index(index) + 1}]")
            return (" " + "".join(shown)) if shown else ""

        text = re.sub(rf"^\s*(?:\*\*)?{re.escape(name)}(?:\*\*)?:\s*", "", text)
        text = TAG.sub(renumber, text).strip()
        # Built here from what was actually fetched, so a made-up source can't appear.
        if order:
            footer = "-# Sources: " + " · ".join(
                f"[{i}] " + (f"<{sources.names[n]}>" if sources.names[n].startswith("http") else sources.names[n])
                for i, n in enumerate(order, 1))
        elif FIGURE.search(text) and not sources.calculated:
            footer = NO_SOURCE_NOTE
        else:
            footer = ""
        return Reply(text, footer)
