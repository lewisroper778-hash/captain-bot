"""All settings come from environment variables, so nothing secret lives in the code."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# name -> (chat completions URL, environment variable holding the key)
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
}

LOCAL_MODEL = "gemma4:e2b-it-qat"      # 4.3 GB, chat, tools and pictures in one
DEFAULT_MODELS = f"groq:openai/gpt-oss-120b,groq:qwen/qwen3.8-27b,ollama:{LOCAL_MODEL}"
DEFAULT_VISION_MODELS = f"groq:qwen/qwen3.8-27b,ollama:{LOCAL_MODEL}"


class ConfigError(RuntimeError):
    """A setting is missing or wrong. The message is written for a person."""


@dataclass(frozen=True)
class Model:
    provider: str
    name: str
    url: str
    key: str = field(repr=False, default="")

    @property
    def local(self) -> bool:
        return self.provider == "ollama"

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.name}"


def _secret(name: str) -> str:
    """A key, or '' if it is missing or still the example text."""
    value = os.getenv(name, "").strip().strip('"\'')
    return "" if value.upper().startswith("PASTE") else value


def _number(name: str, default: int, low: int, high: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(low, min(high, int(raw)))
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, but it is set to {raw!r}.") from None


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    return default if not raw else raw in {"1", "true", "yes", "on"}


def _ids(name: str) -> frozenset[int]:
    found = set()
    for part in os.getenv(name, "").replace(";", ",").split(","):
        part = part.strip()
        if part and part != "0":
            if not part.isdigit():
                raise ConfigError(f"{name} must be Discord ID numbers separated by commas, but it contains {part!r}.")
            found.add(int(part))
    return frozenset(found)


def ollama_url() -> str:
    url = _secret("OLLAMA_URL").rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    if url and not re.fullmatch(r"https?://[^\s/]+(?:/[^\s]*)?", url):
        raise ConfigError("OLLAMA_URL must look like http://192.168.1.10:11434. Copy it from the original Dave's settings.")
    return url


def _choice(name: str, default: str, choices: tuple[str, ...]) -> str:
    value = os.getenv(name, "").strip().lower() or default
    if value not in choices:
        raise ConfigError(f"{name} can be {', '.join(choices)}, and not {value!r}.")
    return value


def parse_models(text: str) -> tuple[Model, ...]:
    """'groq:openai/gpt-oss-120b, openrouter:x/y' -> models whose key is set, in order."""
    models = []
    for entry in text.split(","):
        entry = entry.strip()
        if not entry:
            continue
        provider, _, name = entry.partition(":")
        provider = provider.strip().lower()
        if provider == "ollama" and name.strip():
            if ollama_url():
                models.append(Model(provider, name.strip(), ollama_url()))
            continue
        if provider not in PROVIDERS or not name.strip():
            raise ConfigError(
                f"AI model {entry!r} isn't written correctly. Use provider:model, where the provider is one of "
                + ", ".join([*PROVIDERS, "ollama"]) + ".")
        url, key_name = PROVIDERS[provider]
        key = _secret(key_name)
        if key:
            models.append(Model(provider, name.strip(), url, key))
    return tuple(models)


@dataclass(frozen=True)
class Settings:
    discord_token: str = field(repr=False)
    models: tuple[Model, ...]
    vision_models: tuple[Model, ...]
    groq_key: str = field(repr=False, default="")
    tavily_key: str = field(repr=False, default="")
    channel_ids: frozenset[int] = frozenset()
    extra_names: tuple[str, ...] = ()
    name: str = "Dave"
    swearing: bool = True
    data_dir: Path = Path("/data")
    allow_dms: bool = True
    level: str = "normal"
    sensitivity: str = "normal"
    cooldown: int = 5
    per_user_per_minute: int = 5
    max_images: int = 2
    history_messages: int = 14
    unload_others: bool = True
    local_context: int = 8192
    local_threads: int = 4
    log_level: str = "INFO"

    @property
    def library_dir(self) -> Path:
        return self.data_dir / "manuals"

    @property
    def database(self) -> Path:
        return self.data_dir / "captain.db"


def load() -> Settings:
    token = _secret("DISCORD_TOKEN")
    if not token:
        raise ConfigError("DISCORD_TOKEN is missing. Paste the bot token from the Discord Developer Portal.")
    models = parse_models(os.getenv("AI_MODELS", "").strip() or DEFAULT_MODELS)
    if not models:
        raise ConfigError("He has no brain yet. Add OLLAMA_URL (from the original Dave's settings), GROQ_API_KEY (from console.groq.com), or both.")
    return Settings(
        discord_token=token,
        models=models,
        vision_models=parse_models(os.getenv("AI_VISION_MODELS", "").strip() or DEFAULT_VISION_MODELS),
        groq_key=_secret("GROQ_API_KEY"),
        tavily_key=_secret("TAVILY_API_KEY"),
        channel_ids=_ids("CAPTAIN_CHANNEL_IDS"),
        extra_names=tuple(n.strip() for n in os.getenv("CAPTAIN_NAMES", "").split(",") if n.strip()),
        name=re.sub(r"[^\w .'-]", "", os.getenv("BOT_NAME", "")).strip()[:32] or "Dave",
        swearing=_flag("DAVE_SWEARING", True),
        data_dir=Path(os.getenv("DATA_DIR", "").strip() or "/data"),
        allow_dms=_flag("ALLOW_DMS", True),
        level=_choice("DAVE_LEVEL", "normal", ("called", "normal", "join", "home")),
        sensitivity=_choice("DAVE_SENSITIVITY", "normal", ("low", "normal", "high")),
        cooldown=_number("DAVE_COOLDOWN_MINUTES", 5, 0, 240),
        per_user_per_minute=_number("MESSAGES_PER_USER_PER_MINUTE", 5, 1, 60),
        max_images=_number("MAX_IMAGES", 2, 0, 3),
        history_messages=_number("HISTORY_MESSAGES", 14, 2, 40),
        unload_others=_flag("OLLAMA_UNLOAD_OTHERS", True),
        local_context=_number("OLLAMA_NUM_CTX", 8192, 4096, 32768),
        local_threads=_number("OLLAMA_NUM_THREADS", 4, 1, 64),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
    )
