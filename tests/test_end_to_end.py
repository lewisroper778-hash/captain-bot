"""The whole program against a miniature Discord: sign in, join a server, hear a message, look up weather, reply."""
import asyncio
import json

import discord
import yarl
from aiohttp import web

from captain import discord_bot
from tests.conftest import say

ME = {"id": "1", "username": "captain", "discriminator": "0", "global_name": None, "avatar": None, "bot": True}
LEWIS = {"id": "20", "username": "lewis", "discriminator": "0", "global_name": "Lewis", "avatar": None}
MEMBER = {"roles": [], "joined_at": "2026-01-01T00:00:00+00:00", "deaf": False, "mute": False, "flags": 0}
STAMP = "2026-12-28T01:00:00+00:00"


def as_json(data):
    return web.Response(body=json.dumps(data).encode(), headers={"Content-Type": "application/json"})   # exactly as Discord sends it


def message(ident, author, content):
    return {"id": str(ident), "channel_id": "300", "guild_id": "200", "author": author, "member": MEMBER, "content": content, "timestamp": STAMP,
            "edited_timestamp": None, "tts": False, "mention_everyone": False, "mentions": [], "mention_roles": [], "attachments": [],
            "embeds": [], "pinned": False, "type": 0, "flags": 0}


GUILD = {"id": "200", "name": "Flyers", "owner_id": "20", "roles": [
    {"id": "200", "name": "@everyone", "permissions": str(discord.Permissions.all().value), "position": 0, "color": 0, "hoist": False,
     "managed": False, "mentionable": False, "flags": 0}],
    "emojis": [], "stickers": [], "features": [], "members": [{"user": ME, "nick": "Dodgy Dave", **MEMBER}], "member_count": 2,
    "channels": [{"id": "300", "type": 0, "name": "flight-deck", "position": 0, "permission_overwrites": []}], "threads": [], "presences": [],
    "voice_states": [], "stage_instances": [], "guild_scheduled_events": [], "soundboard_sounds": [], "verification_level": 0,
    "default_message_notifications": 0, "explicit_content_filter": 0, "mfa_level": 0, "premium_tier": 0, "nsfw_level": 0,
    "preferred_locale": "en-GB", "system_channel_flags": 0, "afk_timeout": 60, "unavailable": False, "large": False}


async def test_from_sign_in_to_reply(world, monkeypatch):
    posted, commands, identified, cleared = asyncio.Queue(), asyncio.Queue(), asyncio.Queue(), asyncio.Queue()

    async def gateway(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"op": 10, "d": {"heartbeat_interval": 30000}})
        seq = 0

        async def event(name, data):
            nonlocal seq
            seq += 1
            await ws.send_json({"op": 0, "s": seq, "t": name, "d": data})
        async for frame in ws:
            packet = json.loads(frame.data)
            if packet["op"] == 1:
                await ws.send_json({"op": 11, "d": None})
            if packet["op"] == 2:
                await identified.put(packet["d"])
                await event("READY", {"v": 10, "user": ME, "guilds": [{"id": "200", "unavailable": True}], "session_id": "s",
                                      "resume_gateway_url": str(request.url), "application": {"id": "1", "flags": 0}})
                await event("GUILD_CREATE", GUILD)
                await commands.get()
                await event("MESSAGE_CREATE", message(501, LEWIS, "Dave, what's the wind doing at EGCC, and which runway suits it best?"))
        return ws

    async def rest(request):
        path, method = request.match_info["path"], request.method
        if path == "users/@me":
            return as_json(ME)
        if path == "oauth2/applications/@me":
            return as_json({"id": "1", "name": "Captain", "description": "", "icon": None, "bot_public": False,
                                      "bot_require_code_grant": False, "verify_key": "", "flags": 0, "owner": LEWIS, "team": None, "summary": ""})
        if path == "applications/1/commands" and method == "GET":
            return as_json([{"id": "77", "application_id": "1", "version": "1", "name": "episode", "description": "old", "type": 1}])
        if path == "applications/1/commands" and method == "PUT":
            await cleared.put(await request.json())
            return as_json([])
        if path.endswith("/commands") and method == "PUT":
            body = await request.json()
            await commands.put(body)
            return as_json([{"description": "", **c, "id": str(900 + i), "application_id": "1", "version": "1", "guild_id": "200",
                                       "default_member_permissions": c.get("default_member_permissions")} for i, c in enumerate(body)])
        if path.endswith("/messages") and method == "GET":
            return as_json([message(500, {**LEWIS, "id": "21", "username": "tom", "global_name": "Tom"}, "windy up here")])
        if path.endswith("/messages") and method == "POST":
            body = await request.json()
            await posted.put(body)
            return as_json(message(600, ME, body["content"]))
        return web.Response(status=204)

    app = web.Application()
    app.router.add_get("/ws/", gateway)
    app.router.add_route("*", "/api/{path:.*}", rest)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    monkeypatch.setattr(discord.http.Route, "BASE", f"http://127.0.0.1:{port}/api")
    monkeypatch.setattr(discord.gateway.DiscordWebSocket, "DEFAULT_GATEWAY", yarl.URL(f"ws://127.0.0.1:{port}/ws/"))

    world.script = [say("Blowing old boots, Lewis: 19 gusting 30 from the west [S1].")]
    bot = discord_bot.CaptainBot(world.settings)
    running = asyncio.create_task(bot.start("token"))
    try:
        reply = await asyncio.wait_for(posted.get(), 15)
        intents = (await identified.get())["intents"]
        assert await asyncio.wait_for(cleared.get(), 5) == []              # the old Dave's leftovers
    finally:
        await bot.close()
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)
        await runner.cleanup()
    assert intents & (1 << 15)                                            # message content
    assert reply["content"].startswith("Blowing old boots, Lewis: 19 gusting 30 from the west [1].\n"
                                       "-# Sources: [1] EGCC weather 01:00Z (aviationweather.gov)\n-# By the way, I remember things")
    assert bot.people.manners(20).told and bot.people.due(9e12)[0][:3] == (300, 200, True)      # told once, and the chat is lined up for the diary
    assert reply["message_reference"]["message_id"] == "501" or str(reply["message_reference"]["message_id"]) == "501"
    assert reply["allowed_mentions"]["parse"] == [] and not reply["allowed_mentions"].get("replied_user")
    asked = world.asked[0]["messages"]
    assert asked[0]["content"].startswith("You are Dave, chatting in a Discord server with your mates.") and asked[1]["content"] == "Tom: windy up here"
    assert "RWY 23R: headwind" in asked[-1]["content"]
