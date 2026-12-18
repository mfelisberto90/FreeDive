"""The MCP server end to end, in memory, with a fake screen and fake input."""

import asyncio
import json

from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ElicitResult

from freedive.platforms import FakePlatform
from freedive.server import build


def texts(result):
    return [c.text for c in result.content if c.type == "text"]


def images(result):
    return [c for c in result.content if c.type == "image"]


def session_with(answer):
    platform = FakePlatform()
    asked = []

    async def elicit(context, params):
        asked.append(params.message)
        if answer == "accept":
            return ElicitResult(action="accept", content={"approve": True})
        return ElicitResult(action=answer)

    server = build(session_factory=lambda: platform)
    return platform, asked, server, elicit


async def scenario(answer):
    platform, asked, server, elicit = session_with(answer)
    async with create_connected_server_and_client_session(server, elicitation_callback=elicit) as c:
        tools = sorted(t.name for t in (await c.list_tools()).tools)
        assert tools == ["act", "observe", "set_mode", "status", "stop"]
        status = json.loads(texts(await c.call_tool("status", {}))[0])
        assert status["mode"] == "dry-run" and status["platform"]["backend"] == "fake"
        obs = await c.call_tool("observe", {})
        assert len(images(obs)) == 1
        meta = json.loads(texts(obs)[0])
        assert meta["width"] == 1280
        dry = await c.call_tool("act", {"lines": ["click 100 100"], "observe_after": False})
        assert "would: click 100 100" in texts(dry)[0] and platform.posted == []
        mode = await c.call_tool("set_mode", {"mode": "drive"})
        return platform, asked, mode, c


def test_drive_is_approved_by_the_person():
    async def go():
        platform, asked, mode, c = None, None, None, None
        platform, asked, server, elicit = session_with("accept")
        async with create_connected_server_and_client_session(server, elicitation_callback=elicit) as c:
            await c.call_tool("observe", {})
            mode = await c.call_tool("set_mode", {"mode": "drive"})
            assert not mode.isError and "drive" in texts(mode)[0]
            assert "real mouse and keyboard" in asked[0]
            act = await c.call_tool("act", {"lines": ["click 100 100", "press control+w"]})
            assert "ok: click 100 100" in texts(act)[0]
            assert len(asked) == 2 and "control+w" in asked[1]
            typed = await c.call_tool("act", {"lines": ['type "hello world"'], "observe_after": False})
            assert "ok: type" in texts(typed)[0] and "focused element is unknown" in asked[2]
            assert len(images(act)) == 1  # observe_after
            assert [e.kind for e in platform.posted][:3] == ["mouse_move", "mouse_down", "mouse_up"]

    asyncio.run(go())


def test_drive_declined_stays_dry_run():
    async def go():
        platform, asked, server, elicit = session_with("decline")
        async with create_connected_server_and_client_session(server, elicitation_callback=elicit) as c:
            mode = await c.call_tool("set_mode", {"mode": "drive"})
            assert mode.isError and "declined" in texts(mode)[0]
            status = json.loads(texts(await c.call_tool("status", {}))[0])
            assert status["mode"] == "dry-run"

    asyncio.run(go())


def test_full_scenario_dry_run_first():
    platform, asked, mode, _ = asyncio.run(scenario("accept"))
    assert not mode.isError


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

    asyncio.run(go())
