"""The MCP server end to end, in memory, with a fake screen, fake input and fake voice."""

import array
import asyncio
import json
import math

from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ElicitResult

from freedive.platforms import FakePlatform
from freedive.server import build
from freedive.voice import FakeHotkey, FakeRecorder, Voice


def texts(result):
    return [c.text for c in result.content if c.type == "text"]


def images(result):
    return [c for c in result.content if c.type == "image"]


def tone(seconds=0.5, rate=16000):
    """Loud enough to count as speech for Freefall's heard_speech."""
    return array.array("h", (int(8000 * math.sin(i / 8)) for i in range(int(seconds * rate)))).tobytes()


class Person:
    """Answers FreeDive's prompts: the up-front permissions question and yes/no approvals."""

    def __init__(self, form="decline", approve=True, remember=False):
        self.form = form  # "allow", "decline", or a list of answers ("cancel", ...) used in order
        self.approve, self.remember = approve, remember
        self.asked = []

    async def __call__(self, context, params):
        self.asked.append(params.message)
        props = (params.requestedSchema or {}).get("properties", {})
        if params.message.startswith("FreeDive — permissions"):
            answer = self.form.pop(0) if isinstance(self.form, list) else self.form
            if answer == "allow":
                return ElicitResult(action="accept", content={"approve": True})
            return ElicitResult(action=answer)
        if not self.approve:
            return ElicitResult(action="decline")
        content = {"approve": True}
        if "remember" in props:
            content["remember"] = self.remember
        return ElicitResult(action="accept", content=content)


def server_with(platform=None, voice=None):
    platform = platform or FakePlatform()
    return platform, build(session_factory=lambda: platform, voice_factory=voice)


def run(coro):
    return asyncio.run(coro)


def test_tools_and_dry_run_first():
    async def go():
        platform, server = server_with()
        person = Person(form="decline")
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            tools = sorted(t.name for t in (await c.list_tools()).tools)
            assert tools == ["act", "listen", "observe", "set_mode", "status", "stop"]
            status = json.loads(texts(await c.call_tool("status", {}))[0])
            assert status["mode"] == "dry-run" and status["platform"]["backend"] == "fake"
            assert "declined" in status["permissions"] and not status["drive_granted"]
            obs = await c.call_tool("observe", {})
            assert len(images(obs)) == 1 and json.loads(texts(obs)[0])["width"] == 1280
            dry = await c.call_tool("act", {"lines": ["click 100 100"], "observe_after": False})
            assert "would: click 100 100" in texts(dry)[0] and platform.posted == []
            assert len(person.asked) == 1  # the form, once

    run(go())


def test_first_use_form_grants_everything_up_front():
    async def go():
        factory, made = fake_voice([])
        platform, server = server_with(voice=factory)
        person = Person(form="allow")
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            status = json.loads(texts(await c.call_tool("status", {}))[0])
            assert status["permissions"] == "granted: Drive, typing without asking, voice"
            assert status["drive_granted"] and status["typing_without_asking"] and status["voice"]["hotkey"] == "Ctrl+Space"
            await c.call_tool("observe", {})
            mode = await c.call_tool("set_mode", {"mode": "drive"})
            assert not mode.isError
            typed = await c.call_tool("act", {"lines": ['type "hello world"', "press return"], "observe_after": False})
            assert "ok: type" in texts(typed)[0] and "ok: press return" in texts(typed)[0]
            assert len(person.asked) == 1  # nothing asked after the form
            risky = await c.call_tool("act", {"lines": ["press control+w"], "observe_after": False})
            assert "ok: press control+w" in texts(risky)[0]
            assert len(person.asked) == 2 and "control+w" in person.asked[1]  # risky steps still ask

    run(go())


def test_declined_form_falls_back_to_asking_when_needed():
    async def go():
        platform, server = server_with()
        person = Person(form="decline")
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            await c.call_tool("observe", {})
            mode = await c.call_tool("set_mode", {"mode": "drive"})
            assert not mode.isError
            assert len(person.asked) == 2 and "real mouse and keyboard" in person.asked[1]
            act = await c.call_tool("act", {"lines": ["click 100 100"]})
            assert "ok: click 100 100" in texts(act)[0] and len(images(act)) == 1

    run(go())


def test_drive_declined_stays_dry_run():
    async def go():
        platform, server = server_with()
        person = Person(form="decline", approve=False)
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            mode = await c.call_tool("set_mode", {"mode": "drive"})
            assert mode.isError and "declined" in texts(mode)[0]
            status = json.loads(texts(await c.call_tool("status", {}))[0])
            assert status["mode"] == "dry-run"

    run(go())


def fake_voice(heard, pcm=None):
    """A Voice with a fake hotkey, recorder and transcriber; `heard` is what it transcribes."""
    made = {}

    def factory(on_stop_word, ignore):
        v = Voice(
            hotkey=FakeHotkey("ctrl+space"),
            recorder=FakeRecorder(tone() if pcm is None else pcm),
            transcriber=lambda audio: (heard.pop(0), 12.0),
            on_stop_word=on_stop_word,
            ignore=ignore,
            feedback=False,
        )
        made["voice"] = v
        return v

    return factory, made


def talk(voice):
    voice.hotkey.on_press()
    voice.hotkey.on_release()


def test_listen_returns_what_the_person_said():
    async def go():
        factory, made = fake_voice(["abra a pasta Downloads"])
        platform, server = server_with(voice=factory)
        person = Person(form="allow")
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            status = json.loads(texts(await c.call_tool("status", {}))[0])
            assert status["permissions"].endswith("voice") and status["voice"]["hotkey"] == "Ctrl+Space"
            talk(made["voice"])
            heard = json.loads(texts(await c.call_tool("listen", {"timeout_s": 5}))[0])
            assert heard["heard"] == "abra a pasta Downloads"
            nothing = json.loads(texts(await c.call_tool("listen", {"timeout_s": 1}))[0])
            assert nothing["heard"] is None

    run(go())


def test_listen_asks_for_the_microphone_when_voice_was_not_granted():
    async def go():
        factory, made = fake_voice(["oi"])
        platform, server = server_with(voice=factory)
        person = Person(form="decline")
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            task = asyncio.create_task(c.call_tool("listen", {"timeout_s": 5}))
            for _ in range(100):
                if "voice" in made:
                    break
                await asyncio.sleep(0.02)
            talk(made["voice"])
            heard = json.loads(texts(await task)[0])
            assert heard["heard"] == "oi" and "Turn on FreeDive voice" in person.asked[1]

    run(go())


def test_saying_stop_halts_a_running_batch():
    async def go():
        factory, made = fake_voice(["pare!"])
        platform = FakePlatform()
        original = platform._post

        def post_and_speak(e):
            original(e)
            if e.kind == "mouse_up" and len(platform.posted) < 4:
                talk(made["voice"])  # the person says "pare" mid-task
                import time

                time.sleep(0.2)  # the transcriber thread hears it

        platform._post = post_and_speak
        platform, server = server_with(platform, voice=factory)
        person = Person(form="allow")
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            await c.call_tool("status", {})
            await c.call_tool("observe", {})
            await c.call_tool("set_mode", {"mode": "drive"})
            act = await c.call_tool("act", {"lines": ["click 10 10", "click 20 20", "click 30 30"]})
            out = texts(act)[0]
            assert "ok: click 10 10" in out and "you said “pare!”" in out and "click 30 30" not in out
            again = await c.call_tool("act", {"lines": ["click 1 1"]})
            assert again.isError and "Observe again" in texts(again)[0]

    run(go())


def test_platform_error_is_reported_not_crashing():
    from freedive.platforms import PlatformError

    def broken():
        raise PlatformError("this is a Wayland session")

    async def go():
        server = build(session_factory=broken)
        async with create_connected_server_and_client_session(server) as c:
            status = json.loads(texts(await c.call_tool("status", {}))[0])
            assert "Wayland" in status["error"]
            obs = await c.call_tool("observe", {})
            assert obs.isError and "Wayland" in texts(obs)[0]

    run(go())


def test_an_unseen_permissions_question_is_asked_again():
    async def go():
        factory, made = fake_voice([])
        platform, server = server_with(voice=factory)
        person = Person(form=["cancel", "allow"])
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            first = json.loads(texts(await c.call_tool("status", {}))[0])
            assert "cancelled" in first["permissions"] and not first["drive_granted"]
            second = json.loads(texts(await c.call_tool("status", {}))[0])
            assert second["drive_granted"] and len(person.asked) == 2
            third = json.loads(texts(await c.call_tool("status", {}))[0])
            assert "permissions" not in third and len(person.asked) == 2

    run(go())


def test_permissions_question_gives_up_after_two_unseen_tries():
    async def go():
        platform, server = server_with()
        person = Person(form=["cancel", "cancel", "allow"])
        async with create_connected_server_and_client_session(server, elicitation_callback=person) as c:
            for _ in range(3):
                await c.call_tool("status", {})
            assert len(person.asked) == 2

    run(go())
