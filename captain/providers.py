"""Talks to the AI services. Works down a list of models when one is busy or out of free quota."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
import time
from collections import Counter
from collections.abc import Callable
from typing import Any

import aiohttp

from .config import PROVIDERS, Model

log = logging.getLogger(__name__)

PROVIDER_GROQ_URL = PROVIDERS["groq"][0]
THINK = re.compile(r"<think>.*?(?:</think>|\Z)", re.S | re.I)
MESSAGE_FIELDS = ("role", "content", "tool_calls", "tool_call_id", "name")


class BrainUnavailable(RuntimeError):
    """No model could answer. `retry_after` is seconds, when a service told us."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class TooLarge(RuntimeError):
    """The request is bigger than every available model accepts."""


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


class Brain:
    def __init__(self, session: aiohttp.ClientSession, clock: Callable[[], float] = time.monotonic,
                 timeout: float = 75, short_wait: float = 20):
        self.session = session
        self.clock = clock
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.short_wait = short_wait
        self.resting: dict[str, float] = {}
        self.used: Counter[str] = Counter()
        self.used_day = self._today()
        self.last_error = ""

    @staticmethod
    def _today() -> dt.date:
        return dt.datetime.now(dt.timezone.utc).date()

    def _count(self, model: Model) -> None:
        if self.used_day != self._today():
            self.used.clear()
            self.used_day = self._today()
        self.used[model.label] += 1

    def rest_left(self, model: Model) -> float:
        return max(0.0, self.resting.get(model.label, 0) - self.clock())

    async def chat(self, models: tuple[Model, ...], messages: list[dict], *, tools: list[dict] | None = None,
                   max_tokens: int = 2000) -> tuple[dict, Model]:
        """Return the assistant message and the model that wrote it."""
        if not models:
            raise BrainUnavailable("No model is set up for this.")
        for attempt in range(2):
            too_large = False
            for model in models:
                if self.rest_left(model):
                    continue
                try:
                    return await self._one(model, messages, tools, max_tokens), model
                except TooLarge:
                    too_large = True
                except BrainUnavailable as error:
                    self.last_error = f"{model.label}: {error}"
                    log.warning("%s could not answer: %s", model.label, error)
            if too_large:
                raise TooLarge
            waits = [self.rest_left(m) for m in models if self.rest_left(m)]
            wait = min(waits) if waits else None
            if attempt == 0 and wait is not None and wait <= self.short_wait:
                await asyncio.sleep(wait + 0.3)
                continue
            raise BrainUnavailable("Every model is busy, out of quota or offline.", wait)
        raise BrainUnavailable("Every model is busy, out of quota or offline.")

    async def _one(self, model: Model, messages: list[dict], tools: list[dict] | None, max_tokens: int) -> dict:
        payload: dict[str, Any] = {
            "model": model.name,
            "messages": [{k: m[k] for k in MESSAGE_FIELDS if k in m} for m in messages],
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
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise BrainUnavailable("sent an answer I couldn't read") from None
        content = THINK.sub("", message.get("content") or "").strip()
        calls = message.get("tool_calls") or []
        if not content and not calls:
            raise BrainUnavailable("sent an empty answer")
        clean: dict[str, Any] = {"role": "assistant", "content": content}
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
