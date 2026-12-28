"""Swapping the old models for Dave's own, against a stand-in Ollama."""
import asyncio
import json
from dataclasses import replace

import pytest
from aiohttp import web

from captain import config
from captain.captain import Captain, Request
from captain.config import Model
from captain.discord_bot import CaptainBot
from captain.providers import BrainUnavailable
from captain.residence import Residence
from tests.conftest import say

GEMMA = "gemma4:e2b-it-qat"
OLD = ["nemotron-3.5-bolt:e2b", "qwen3.5:2b"]


def about(texts):
    """Stands in for meaning: each topic word is a direction, so sentences about the same thing point the same way."""
    topics = [("plane", "aircraft", "fly", "flies", "a320", "737", "jet"), ("engine", "motor", "apu", "start"), ("food", "curry", "eat", "chips", "hungry"), ("crash", "stutter", "freez", "broke"), ("weather", "wind", "storm")]
    return [tuple([0.05] + [float(sum(w in t.lower() for w in topic)) for topic in topics]) for t in texts]


class Ollama:
    slow, parrot = 0, None

    def __init__(self):
        self.loaded, self.installed, self.chats, self.replies, self.log = list(OLD), list(OLD), [], [], []
        self.options, self.refuse_load = {}, False

    async def names(self, request):
        which = self.loaded if request.path.endswith("ps") else self.installed
        return web.json_response({"models": [{"name": n} for n in which]})

    async def generate(self, request):
        body = await request.json()
        name = body["model"]
        assert not body.get("prompt")
        if body["keep_alive"] == 0:
            self.log.append(f"unload {name}")
            self.loaded.remove(name)
        else:
            assert body["keep_alive"] == -1
            if name not in self.installed:
                return web.json_response({"error": "not found"}, status=404)
            self.log.append(f"load {name}")
            self.options = body["options"]
            if not self.refuse_load:
                self.loaded.append(name)
        return web.json_response({"done": True})

    async def pull(self, request):
        name = (await request.json())["model"]
        self.log.append(f"pull {name}")
        self.installed.append(name)
        lines = [{"status": "pulling manifest"}, {"total": 4_300_000_000, "completed": 2_150_000_000}, {"status": "success"}]
        return web.Response(body="".join(json.dumps(x) + "\n" for x in lines).encode())

    async def chat(self, request):
        body = await request.json()
        self.chats.append(body)
        await asyncio.sleep(self.slow)
        message = self.parrot(body) if self.parrot and "format" not in body else self.replies.pop(0) if self.replies else None
        if not message:
            return web.json_response({"error": "nothing to say"}, status=500)
        return web.json_response({"message": message, "done": True, "prompt_eval_count": 400, "prompt_eval_duration": 5e9, "eval_count": 40, "eval_duration": 4e9})


@pytest.fixture
async def nas(world):
    ollama = Ollama()
    app = web.Application(client_max_size=30_000_000)
    app.router.add_get("/api/ps", ollama.names)
    app.router.add_get("/api/tags", ollama.names)
    app.router.add_post("/api/generate", ollama.generate)
    app.router.add_post("/api/pull", ollama.pull)
    app.router.add_post("/api/chat", ollama.chat)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    ollama.model = Model("ollama", GEMMA, f"http://127.0.0.1:{runner.addresses[0][1]}")
    settings = replace(world.settings, models=(*world.settings.models, ollama.model), vision_models=(*world.settings.vision_models, ollama.model))
    ollama.home = Residence(world.session, settings, world.brain, pause=0)
    ollama.captain = Captain(settings, world.brain, world.toolbox, world.library)
    ollama.settings, ollama.world = settings, world
    yield ollama
    await runner.cleanup()


async def test_old_models_out_new_model_in_and_staying(nas):
    await nas.home.settle()
    assert nas.log == [f"unload {OLD[0]}", f"unload {OLD[1]}", f"pull {GEMMA}", f"load {GEMMA}"]
    assert nas.loaded == [GEMMA] and nas.home.state == "in memory for good"
    assert OLD[0] in nas.installed                          # unloaded, never deleted
    await nas.home.settle()
    assert len(nas.log) == 4                                # nothing to do the second time
    nas.loaded.clear()                                      # Ollama restarted
    await nas.home.settle()
    assert nas.log[4:] == [f"load {GEMMA}"]


async def test_gemma_is_the_only_model_he_asks_ollama_for(nas):
    """Two models in turn meant that, with room for one, every message pushed Gemma out and loaded it again."""
    nas.loaded.append("all-minilm:22m")                     # left there by version 2.0.0
    await nas.home.settle()
    assert nas.loaded == [GEMMA] and [m.name for m in nas.home.wanted] == [GEMMA]


async def test_reloads_are_counted(nas):
    nas.world.brain._timed({"load_duration": 90_000_000})
    assert nas.world.brain.loads == 0
    nas.world.brain._timed({"load_duration": 14_000_000_000})
    assert nas.world.brain.loads == 1 and nas.world.brain.last_load > 0


async def test_he_never_fights_the_old_dave(nas):
    await nas.home.settle()
    nas.loaded.append(OLD[0])
    await nas.home.settle()
    assert nas.home.others == [OLD[0]] and nas.log.count(f"unload {OLD[0]}") == 1


async def test_unloading_can_be_turned_off_and_low_memory_is_explained(nas):
    nas.home.settings = replace(nas.settings, unload_others=False)
    await nas.home.settle()
    assert not any(x.startswith("unload") for x in nas.log)
    nas.loaded.clear()
    nas.refuse_load = True
    with pytest.raises(LookupError, match="short of RAM"):
        await nas.home.settle()


async def test_gemma_takes_over_when_groq_runs_out(nas):
    limit = (429, {"error": {"message": "daily"}}, {"retry-after": "3600"})
    nas.world.script = [limit, limit]
    await nas.home.settle()
    nas.world.library.add_note("Pack reset is ten seconds", "Lewis")
    nas.replies = [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "search_manuals", "arguments": {"query": "pack reset"}}}]},
                   {"role": "assistant", "content": "Ten seconds off, then back on [S1]."}]
    reply = await nas.captain.answer("Dave", Request([], "Lewis", "thing is broken"))
    assert reply.text == "Ten seconds off, then back on [1]." and reply.footer == "-# Sources: [1] Note 1"
    first, second = nas.chats
    assert first["keep_alive"] == -1 and first["think"] is False and first["model"] == GEMMA
    # Different load settings would make Ollama reload the model on every message.
    assert {k: first["options"][k] for k in nas.options} == nas.options
    assert second["messages"][-2]["tool_calls"][0]["function"]["arguments"] == {"query": "pack reset"}
    assert second["messages"][-1]["role"] == "tool" and second["messages"][-1]["tool_name"] == "search_manuals"


async def test_pictures_reach_gemma_in_its_own_format(nas):
    nas.world.script = [(429, {}, {"retry-after": "3600"})]
    nas.replies = [{"role": "assistant", "content": "ENG 1 FAIL."}]
    await nas.captain.answer("Dave", Request([], "Lewis", "what's this", images=["data:image/jpeg;base64,QUJD"]))
    sent = nas.chats[0]["messages"][-1]
    assert sent["images"] == ["QUJD"] and "what's this" in sent["content"]


async def test_when_everything_is_down_the_wait_is_still_given(nas):
    limit = (429, {}, {"retry-after": "3600"})
    nas.world.script = [limit, limit]
    nas.replies = [{"role": "assistant", "content": ""}]
    with pytest.raises(BrainUnavailable) as error:
        await nas.captain.answer("Dave", Request([], "Lewis", "why won't my APU start?"))
    assert error.value.retry_after > 3000


async def test_groq_answers_first_when_it_can(nas):
    nas.world.script = [say("Morning.")]
    assert (await nas.captain.answer("Dave", Request([], "Lewis", "is the ILS up at Leeds?"))).text == "Morning." and not nas.chats


def test_settings_with_only_the_nas(monkeypatch):
    for name in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "AI_MODELS", "AI_VISION_MODELS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DISCORD_TOKEN", "abc")
    monkeypatch.setenv("OLLAMA_URL", "192.168.1.10:30068/")
    settings = config.load()
    assert [(m.label, m.url) for m in settings.models] == [(f"ollama:{GEMMA}", "http://192.168.1.10:30068")]
    assert settings.vision_models == settings.models
    monkeypatch.setenv("OLLAMA_URL", "ask harry")
    with pytest.raises(config.ConfigError, match="OLLAMA_URL"):
        config.load()


@pytest.mark.parametrize("text", ["morning mate", "Dave, how are you?", "cheers skipper", "tell us a joke", "you're a legend", "you alright?", "night all"])
async def test_chatter_stays_at_home(nas, text):
    nas.replies = [{"role": "assistant", "content": "Aye."}]
    assert (await nas.captain.answer("Dave", Request([], "Lewis", text))).text == "Aye."
    assert not nas.world.asked and "tools" not in nas.chats[0]


@pytest.mark.parametrize("text", ["why won't my APU start?", "what is VNAV", "the packs keep dropping out", "it says IR ALIGN", "why does MSFS keep crashing?",
                                  "how do I trim an A320?", "who invented the jet engine for aircraft?", "A320 crosswind limit", "what do four red PAPI lights mean?"])
async def test_real_questions_go_to_the_stronger_model(nas, text):
    nas.world.script = [say("Right then.")]
    assert (await nas.captain.answer("Dave", Request([], "Lewis", text))).text == "Right then." and not nas.chats


async def test_answering_daves_question_is_not_chatter(nas):
    from captain.captain import Line
    nas.world.script = [say("Got it.")]
    await nas.captain.answer("Dave", Request([Line("Dave", "Which sim are you in?", mine=True, went="online")], "Lewis", "the new one"))
    assert nas.world.asked and not nas.chats


async def test_chatter_never_goes_online_even_if_home_is_down(nas):
    nas.world.script = [say("Morning.")]
    nas.replies = [{"role": "assistant", "content": ""}]
    with pytest.raises(BrainUnavailable):
        await nas.captain.answer("Dave", Request([], "Lewis", "morning mate"))
    assert not nas.world.asked                                                  # a hello is never worth one of fifty requests
