import pytest

from captain import config


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in ("DISCORD_TOKEN", "OLLAMA_URL", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "TAVILY_API_KEY", "AI_MODELS", "CAPTAIN_CHANNEL_IDS"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_missing_things_are_explained(clean):
    with pytest.raises(config.ConfigError, match="DISCORD_TOKEN is missing"):
        config.load()
    clean.setenv("DISCORD_TOKEN", "abc")
    clean.setenv("GROQ_API_KEY", "PASTE_GROQ_KEY_HERE")
    with pytest.raises(config.ConfigError, match="GROQ_API_KEY"):
        config.load()


def test_defaults_and_custom_models(clean):
    clean.setenv("DISCORD_TOKEN", "abc")
    clean.setenv("GROQ_API_KEY", "secret-key")
    clean.setenv("CAPTAIN_CHANNEL_IDS", "123, 456")
    settings = config.load()
    assert [m.name for m in settings.models] == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
    assert settings.channel_ids == {123, 456}
    assert "secret-key" not in repr(settings) and "abc" not in repr(settings)
    clean.setenv("AI_MODELS", "openrouter:some/model,groq:openai/gpt-oss-120b")
    assert [m.label for m in config.load().models] == ["groq:openai/gpt-oss-120b"]
    clean.setenv("AI_MODELS", "gpt")
    with pytest.raises(config.ConfigError, match="provider:model"):
        config.load()
    clean.setenv("AI_MODELS", "")
    clean.setenv("CAPTAIN_CHANNEL_IDS", "#general")
    with pytest.raises(config.ConfigError, match="CAPTAIN_CHANNEL_IDS"):
        config.load()
