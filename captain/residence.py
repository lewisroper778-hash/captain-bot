"""Moves the previous models out of Ollama's memory and keeps Dave's own model in, for good."""
from __future__ import annotations

import asyncio
import json
import logging

import aiohttp

from .config import Model, Settings
from .providers import Brain
from .recall import MODEL as MEANING

log = logging.getLogger(__name__)
QUICK = aiohttp.ClientTimeout(total=20)


def same(a: str, b: str) -> bool:
    return a.removesuffix(":latest").casefold() == b.removesuffix(":latest").casefold()


class Residence:
    def __init__(self, session: aiohttp.ClientSession, settings: Settings, brain: Brain, pause: float = 1):
        self.session, self.settings, self.brain, self.pause = session, settings, brain, pause
        every = {m.name: m for m in (*settings.models, *settings.vision_models) if m.local}
        self.wanted = list(every.values())
        if self.wanted:                         # 46 MB, so that he can remember by meaning
            self.wanted.append(Model("ollama", MEANING, self.wanted[0].url))
        self.state = "starting" if self.wanted else ""
        self.others: list[str] = []
        self.moved_out = False

    async def run(self) -> None:
        while self.wanted:
            try:
                await self.settle()
                wait = 300.0
            except (aiohttp.ClientError, asyncio.TimeoutError, LookupError, ValueError) as error:
                self.state = f"can't use Ollama ({error or type(error).__name__})"
                log.warning("Local model: %s. Trying again in a minute.", self.state)
                wait = 60.0
            await asyncio.sleep(wait * self.pause)

    async def settle(self) -> None:
        """Once: unload what was there before. Always: make sure his own model is installed and loaded."""
        loaded = await self._names("ps")
        if not self.moved_out:
            if self.settings.unload_others:
                await self._move_out([n for n in loaded if not any(same(n, m.name) for m in self.wanted)])
                loaded = await self._names("ps")
            self.moved_out = True
        self.others = [n for n in loaded if not any(same(n, m.name) for m in self.wanted)]
        if self.others:
            # Never fight over memory. If this is the old Dave, he needs stopping.
            log.warning("Also in Ollama's memory: %s. If the original Dave is still running, stop him.", ", ".join(self.others))
        for model in self.wanted:
            if any(same(n, model.name) for n in loaded):
                continue
            if not any(same(n, model.name) for n in await self._names("tags")):
                await self._download(model.name)
            self.state = "loading into memory"
            log.info("Loading %s into memory", model.name)
            # An empty request loads the model. keep_alive -1 means it stays until told otherwise.
            if model.name == MEANING:
                await self._post("embed", {"model": model.name, "input": "hello", "keep_alive": -1}, 120)
            else:
                await self._post("generate", {"model": model.name, "keep_alive": -1, "options": self.brain.local_load}, 600)
            if not any(same(n, model.name) for n in await self._names("ps")):
                raise LookupError(f"{model.name} didn't stay in memory, the server may be short of RAM")
            log.info("%s is loaded and will stay in memory", model.name)
        self.state = "in memory for good"

    async def _move_out(self, names: list[str]) -> None:
        for name in names:
            log.info("Unloading %s from memory (it stays installed)", name)
            await self._post("generate", {"model": name, "keep_alive": 0}, 60)
        for _ in range(30):
            left = [n for n in await self._names("ps") if n in names]
            if not left:
                return
            await asyncio.sleep(self.pause)
        log.warning("Still in memory: %s", ", ".join(left))

    @property
    def base(self) -> str:
        return self.wanted[0].url

    async def _names(self, what: str) -> list[str]:
        async with self.session.get(f"{self.base}/api/{what}", timeout=QUICK) as response:
            if response.status != 200:
                raise LookupError(f"error {response.status}")
            data = await response.json(content_type=None)
        return [str(m.get("name") or m.get("model")) for m in (data.get("models") or []) if isinstance(m, dict)]

    async def _post(self, what: str, payload: dict, seconds: float) -> None:
        async with self.session.post(f"{self.base}/api/{what}", json={**payload, "stream": False},
                                     timeout=aiohttp.ClientTimeout(total=seconds)) as response:
            text = (await response.text())[:200]
            if response.status != 200:
                raise LookupError(f"error {response.status}: {text}")

    async def _download(self, name: str) -> None:
        log.info("Downloading %s. This happens once and can take a while.", name)
        self.state, shown = "downloading", -10
        async with self.session.post(f"{self.base}/api/pull", json={"model": name, "stream": True},
                                     timeout=aiohttp.ClientTimeout(total=None, sock_read=600)) as response:
            if response.status != 200:
                raise LookupError(f"download error {response.status}")
            async for line in response.content:
                step = json.loads(line) if line.strip() else {}
                if step.get("error"):
                    raise LookupError(f"download failed: {str(step['error'])[:120]}")
                if step.get("total", 0) > 50_000_000:
                    percent = int(100 * step.get("completed", 0) / step["total"])
                    self.state = f"downloading, {percent}%"
                    if percent >= shown + 10:
                        shown = percent
                        log.info("Downloading %s: %s%%", name, percent)
        log.info("Downloaded %s", name)
