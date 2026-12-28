"""Talks to the AI services. Works down a list of models when one is busy or out of free quota."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import re
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from contextvars import ContextVar
from typing import Any

import aiohttp

from .config import PROVIDERS, Model
from . import screenshots
from .files import scrub
from .privacy import marked, unmark

log = logging.getLogger(__name__)

PROVIDER_GROQ_URL = PROVIDERS["groq"][0]
THINK = re.compile(r"<think>.*?(?:</think>|\Z)", re.S | re.I)
MESSAGE_FIELDS = ("role", "content", "tool_calls", "tool_call_id", "name")


class BrainUnavailable(RuntimeError):
    """No model could answer. `retry_after` is seconds, when a service told us."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class HomeAsleep(BrainUnavailable):
    """The home model didn't answer, and this wasn't worth an online request."""


class TooLarge(RuntimeError):
    """The request is bigger than every available model accepts."""


@dataclass
class Tally:
    """What it took to write one answer, counted as it happens."""
    requests: Counter = field(default_factory=Counter)      # every request sent, by model, whether or not it worked
    seconds: float = 0.0                                    # spent waiting for models
    answered: str = ""                                      # the model that wrote the words, in its own service's name for it
    failed: list[str] = field(default_factory=list)
    searches: int = 0

    @property
    def online(self) -> int:
        return sum(n for (_, local), n in self.requests.items() if not local)


TALLY: ContextVar[Tally | None] = ContextVar("tally", default=None)
BACKGROUND: ContextVar[bool] = ContextVar("background", default=False)     # set while the benchmark is asking, so that it gives way to people


def _without_secrets(message: dict) -> dict:
    """The last thing before anything goes online: passwords, keys, emails, phone numbers and names in file paths come out, wherever they were typed or found."""
    content = message.get("content")
    if isinstance(content, str):
        return {**message, "content": scrub(content)}
    if isinstance(content, list):
        return {**message, "content": [{**p, "text": scrub(p["text"])} if p.get("type") == "text" else p for p in content]}
    return message


SLOW_LOAD = 2_000_000_000                # nanoseconds. Less than this is only Ollama checking that it's there


class Interrupted(BrainUnavailable):
    """Background work gave way to a person."""


def _extras(model: Model, max_tokens: int) -> dict[str, Any]:
    """Options that differ between model families."""
    extra: dict[str, Any] = {}
    if model.provider == "openai":
        extra["max_completion_tokens"] = max_tokens
        return extra
    if model.provider == "openrouter":
        extra["max_tokens"] = max_tokens
        return extra
    extra["max_completion_tokens"] = max_tokens
    extra["temperature"] = 0.3
    if "gpt-oss" in model.name:
        extra.update(reasoning_effort="medium", include_reasoning=False)
    elif "qwen" in model.name:
        extra.update(reasoning_effort="low", reasoning_format="hidden")
    return extra


def _retry_after(headers, body: str) -> float:
    if "per-day" in body:                       # OpenRouter's free allowance, which starts again at midnight UTC
        now = dt.datetime.now(dt.timezone.utc)
        return 86400 - (now.hour * 3600 + now.minute * 60 + now.second)
    raw = headers.get("retry-after", "")
    try:
        return max(1.0, float(raw))
    except ValueError:
        pass
    # e.g. "Please try again in 7m12.5s"
    found = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", body)
    if found and any(found.groups()):
        hours, minutes, seconds = (float(g or 0) for g in found.groups())
        return max(1.0, hours * 3600 + minutes * 60 + seconds)
    return 60.0


def _object(arguments: Any) -> dict:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:
            return {}
    return arguments if isinstance(arguments, dict) else {}


class Brain:
    def __init__(self, session: aiohttp.ClientSession, clock: Callable[[], float] = time.monotonic,
                 timeout: float = 75, short_wait: float = 20, local_context: int = 8192, local_threads: int = 4):
        self.session = session
        self.clock = clock
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.short_wait = short_wait
        # Ollama reloads a model whenever these change, so every request must send the same ones.
        self.local_load = {"num_ctx": local_context, "num_thread": local_threads}
        self.local_lock = asyncio.Lock()        # one answer at a time on a home processor
        self.diary: asyncio.Task | None = None  # background work, dropped as soon as somebody wants an answer
        self.local_timeout = aiohttp.ClientTimeout(total=420)
        self.resting: dict[str, float] = {}
        self.used: Counter[str] = Counter()
        self.tokens: Counter[str] = Counter()
        self.used_day = self._today()
        self.keep: Callable[[str], None] | None = None
        self.last_error = ""
        self.loads, self.last_load = 0, 0.0     # times Ollama had let go of the home model
        self.pace: dict[str, float] = {}        # how fast the home model reads and writes, measured from its own replies

    @staticmethod
    def _today() -> dt.date:
        return dt.datetime.now(dt.timezone.utc).date()

    def remember_use(self, today: dict[str, int], keep: Callable[[str], None]) -> None:
        """Carry on counting from before a restart, and write down each request from here on."""
        self.used.update(today)
        self.keep = keep

    def new_day(self) -> None:
        if self.used_day != self._today():
            self.used.clear()
            self.tokens.clear()
            self.used_day = self._today()

    def _count(self, model: Model) -> None:
        self.new_day()
        self.used[model.label] += 1
        if tally := TALLY.get():
            tally.requests[model.label, model.local] += 1
        if self.keep:
            self.keep(model.label)

    def rest_left(self, model: Model) -> float:
        return max(0.0, self.resting.get(model.label, 0) - self.clock())

    def chat_room(self) -> int:
        """How many characters of recent chat the home model gets, so that a slow processor isn't kept reading for longer than about eight seconds."""
        return int(min(2400, max(500, self.pace["read"] * 8 * 4))) if self.pace.get("read") else 1400

    def _timed(self, body) -> None:
        """Ollama says how long each part took, and whether it had to load the model first, which should never happen once he's settled in."""
        try:
            if body.get("load_duration", 0) > SLOW_LOAD:
                self.loads, self.last_load = self.loads + 1, time.time()
                log.warning("Ollama had to load the home model again, which took %.0f seconds", body["load_duration"] / 1e9)
            for name, count, spent in (("read", "prompt_eval_count", "prompt_eval_duration"), ("write", "eval_count", "eval_duration")):
                if body.get(count, 0) >= 20 and body.get(spent, 0) > 0:
                    speed = body[count] / (body[spent] / 1e9)
                    self.pace[name] = 0.7 * self.pace[name] + 0.3 * speed if name in self.pace else speed
        except (AttributeError, TypeError):
            pass

    async def chat(self, models: tuple[Model, ...], messages: list[dict], *, tools: list[dict] | None = None,
                   max_tokens: int = 2000, lively: bool = False) -> tuple[dict, Model]:
        """Return the assistant message and the model that wrote it."""
        if not models:
            raise BrainUnavailable("No model is set up for this.")
        for attempt in range(2):
            too_large = False
            for model in models:
                if self.rest_left(model):
                    continue
                tally, began = TALLY.get() or Tally(), time.monotonic()
                try:
                    message = await self._one(model, messages, tools, max_tokens, lively)
                    tally.answered = message.pop("model", "") or model.name
                    return message, model
                except TooLarge:
                    too_large = True
                except BrainUnavailable as error:
                    tally.failed.append(f"{model.name}: {error}")
                    self.last_error = f"{model.label}: {error}"
                    log.warning("%s could not answer: %s", model.label, error)
                finally:
                    tally.seconds += time.monotonic() - began
            if too_large:
                raise TooLarge
            waits = [self.rest_left(m) for m in models if self.rest_left(m)]
            wait = min(waits) if waits else None
            if attempt == 0 and wait is not None and wait <= self.short_wait:
                await asyncio.sleep(wait + 0.3)
                continue
            raise BrainUnavailable("Every model is busy, out of quota or offline.", wait)
        raise BrainUnavailable("Every model is busy, out of quota or offline.")

    async def _local(self, model: Model, messages: list[dict], tools: list[dict] | None, max_tokens: int, lively: bool = False) -> dict:
        """The same conversation in Ollama's own format, which is the only way to keep a model loaded for good."""
        converted = []
        for message in unmark(messages):
            item: dict[str, Any] = {"role": message["role"], "content": message.get("content") or ""}
            if isinstance(item["content"], list):
                parts, item["content"] = item["content"], ""
                for part in parts:
                    if part.get("type") == "text":
                        item["content"] += part["text"]
                    elif part.get("type") == "image_url":
                        item.setdefault("images", []).append(part["image_url"]["url"].split(",", 1)[-1])
            if message.get("tool_calls"):
                item["tool_calls"] = [{"function": {"name": c["function"].get("name"), "arguments": _object(c["function"].get("arguments"))}}
                                      for c in message["tool_calls"]]
            if message["role"] == "tool":
                item["tool_name"] = message.get("name")
            converted.append(item)
        payload: dict[str, Any] = {
            "model": model.name, "messages": converted, "stream": False, "think": False, "keep_alive": -1,
            "options": {**self.local_load, "num_predict": min(max_tokens, 700),
                        **({"temperature": 0.8, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.08} if lively else {"temperature": 0.3})}}
        if tools:
            payload["tools"] = tools
        if BACKGROUND.get():
            try:
                return self._read(await self._in_the_background(model, payload))
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                raise BrainUnavailable(f"Ollama couldn't be reached ({type(error).__name__})") from None
        if self.diary:
            self.diary.cancel()                 # closing the connection makes Ollama stop straight away
        async with self.local_lock:
            self._count(model)
            try:
                async with self.session.post(f"{model.url}/api/chat", json=payload, timeout=self.local_timeout) as response:
                    if response.status != 200:
                        self.resting[model.label] = self.clock() + 15
                        raise BrainUnavailable("the model isn't downloaded yet" if response.status == 404
                                               else f"Ollama error {response.status}")
                    body = await response.json(content_type=None)
                    self._timed(body)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                self.resting[model.label] = self.clock() + 15
                raise BrainUnavailable(f"Ollama couldn't be reached ({type(error).__name__})") from None
        return self._read(body)

    @staticmethod
    def _read(body) -> dict:
        """Ollama's answer in the shape everything else uses."""
        message = body.get("message") if isinstance(body, dict) else None
        if not isinstance(message, dict):
            raise BrainUnavailable("sent an answer I couldn't read")
        content = THINK.sub("", message.get("content") or "").strip()
        calls = [{"id": f"local_{i}", "type": "function", "function": {
                    "name": c["function"].get("name"), "arguments": json.dumps(_object(c["function"].get("arguments")))}}
                 for i, c in enumerate(message.get("tool_calls") or []) if isinstance(c, dict) and isinstance(c.get("function"), dict)]
        if not content and not calls:
            raise BrainUnavailable("sent an empty answer")
        return {"role": "assistant", "content": content, "model": str(body.get("model") or ""), **({"tool_calls": calls} if calls else {})}

    async def _in_the_background(self, model: Model, payload: dict) -> dict:
        """One request to the home model that is dropped the moment somebody wants an answer."""
        async def work():
            async with self.session.post(f"{model.url}/api/chat", json=payload, timeout=self.local_timeout) as response:
                if response.status != 200:
                    raise BrainUnavailable(f"Ollama error {response.status}")
                return await response.json(content_type=None)

        async with self.local_lock:
            self._count(model)
            self.diary = asyncio.ensure_future(work())
            try:
                await asyncio.wait({self.diary})
                if self.diary.cancelled():
                    raise Interrupted("somebody wanted an answer")
                return self.diary.result()
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                raise BrainUnavailable(f"no usable answer ({type(error).__name__})") from None
            finally:
                self.diary.cancel()
                self.diary = None

    async def warm(self, model: Model, system: str) -> None:
        """Have the home model read his character again after other work, so that the next person doesn't wait while it does."""
        await self._in_the_background(model, {
            "model": model.name, "messages": [{"role": "system", "content": system}, {"role": "user", "content": "."}], "stream": False, "think": False, "keep_alive": -1,
            "options": {**self.local_load, "num_predict": 1, "temperature": 0}})

    async def form(self, model: Model, text: str, shape: dict) -> dict:
        """Have the home model fill in a form. Used for the diary, and never sent anywhere else."""
        if not model.local:
            raise BrainUnavailable("the diary is only ever read by the home model")
        payload = {"model": model.name, "messages": [{"role": "user", "content": unmark(text)}], "stream": False, "think": False, "keep_alive": -1, "format": shape,
                   "options": {**self.local_load, "num_predict": 900, "temperature": 0.1}}
        try:
            form = json.loads((await self._in_the_background(model, payload))["message"]["content"])
        except (ValueError, KeyError, TypeError) as error:
            raise BrainUnavailable(f"no usable answer ({type(error).__name__})") from None
        if not isinstance(form, dict):
            raise BrainUnavailable("no usable answer")
        return form

    async def _one(self, model: Model, messages: list[dict], tools: list[dict] | None, max_tokens: int, lively: bool = False) -> dict:
        if model.local:
            return await self._local(model, messages, tools, max_tokens, lively)
        if marked(messages):
            log.error("Stopped something personal from being sent to %s. This is a bug, please report it.", model.label)
            raise BrainUnavailable("personal memories are never sent online")
        if any(not screenshots.checked(part["image_url"]["url"]) for m in messages if isinstance(m.get("content"), list) for part in m["content"] if part.get("type") == "image_url"):
            log.error("Stopped a picture that hadn't been checked from being sent to %s. This is a bug, please report it.", model.label)
            raise BrainUnavailable("pictures are only sent online after personal details are painted over")
        payload: dict[str, Any] = {
            "model": model.name,
            "messages": [_without_secrets({k: m[k] for k in MESSAGE_FIELDS if k in m}) for m in messages],
            **_extras(model, max_tokens),
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        optional = [k for k in ("reasoning_effort", "include_reasoning", "reasoning_format", "temperature") if k in payload]
        while True:
            status, headers, body, text = await self._post(model, payload)
            if status == 200:
                break
            if status == 400 and optional and re.search(r"reasoning|temperature|unsupported|property", text, re.I):
                # The service changed which options it takes. Carry on without them.
                for key in optional:
                    payload.pop(key, None)
                optional = []
                continue
            self._fail(model, status, headers, text)
        try:
            self.tokens[model.label] += int((body.get("usage") or {}).get("total_tokens") or 0)
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise BrainUnavailable("sent an answer I couldn't read") from None
        content = THINK.sub("", message.get("content") or "").strip()
        calls = message.get("tool_calls") or []
        if not content and not calls:
            raise BrainUnavailable("sent an empty answer")
        clean: dict[str, Any] = {"role": "assistant", "content": content, "model": str(body.get("model") or "")}
        if calls:
            clean["tool_calls"] = calls
        return clean

    async def _post(self, model: Model, payload: dict) -> tuple[int, Any, Any, str]:
        self._count(model)
        try:
            async with self.session.post(model.url, json=payload, timeout=self.timeout,
                                         headers={"Authorization": f"Bearer {model.key}"}) as response:
                if response.status == 200:
                    return 200, response.headers, await response.json(content_type=None), ""
                return response.status, response.headers, None, (await response.text())[:2000]
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
            self.resting[model.label] = self.clock() + 15
            raise BrainUnavailable(f"couldn't be reached ({type(error).__name__})") from None

    def _fail(self, model: Model, status: int, headers, text: str) -> None:
        if status == 413 or (status == 400 and re.search(r"context.length|too large|reduce the length", text, re.I)):
            raise TooLarge
        if status == 429:
            if re.search(r"request too large", text, re.I):
                raise TooLarge
            wait = _retry_after(headers, text)
            self.resting[model.label] = self.clock() + wait
            raise BrainUnavailable(f"limit reached, back in {wait:.0f}s")
        if status in (401, 403):
            self.resting[model.label] = self.clock() + 600
            raise BrainUnavailable("the key was refused, check it")
        if status in (402, 404):
            self.resting[model.label] = self.clock() + 600
            raise BrainUnavailable("model not available on this account" if status == 404 else "the account needs credit")
        if status >= 500:
            self.resting[model.label] = self.clock() + 15
        # The response text can quote the conversation, so only its start goes in the log.
        raise BrainUnavailable(f"error {status} {text[:160]!r}")
