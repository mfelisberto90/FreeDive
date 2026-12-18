"""FreeDive's MCP server (stdio): observe, act, set_mode, stop, status.

Approvals never come from the model. Drive mode and every action Freefall's
safety gate wants confirmed are put to the person through MCP elicitation,
which Claude Code shows as a prompt. A client that cannot show one gets a
refusal instead (fail closed), except Drive, which the person can pre-approve
by setting FREEDIVE_ALLOW_DRIVE=1 in their own environment.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ClientCapabilities, ElicitationCapability, ImageContent, TextContent
from pydantic import BaseModel, Field

from . import __version__
from .engine import ActResult, Session, SessionError, b64
from .platforms import PlatformError, make_platform

INSTRUCTIONS = """FreeDive lets you see this computer's screen and, once the person approves Drive mode,
use its mouse and keyboard. Loop: observe -> plan a few command lines in the screenshot's pixel
coordinates -> act -> look at the screenshot act returns -> repeat. Start in dry-run. Never ask for
or type passwords, payment details or other secrets; ask the person to do those steps."""


class Approval(BaseModel):
    approve: bool = Field(default=False, description="Allow it")


class ApprovalRemember(BaseModel):
    approve: bool = Field(default=False, description="Allow it")
    remember: bool = Field(
        default=False,
        description="Don't ask again this session when the focused element is unknown (typing text with spaces)",
    )


async def ask_person(ctx: Context, message: str, rememberable: bool = False) -> tuple[bool | None, bool]:
    """(approved, remember) from the person; approved is None when the client
    cannot ask. A cancelled prompt (or a headless `claude -p` run, which
    cancels every prompt) counts as declined."""
    try:
        if not ctx.session.check_client_capability(ClientCapabilities(elicitation=ElicitationCapability())):
            return None, False
        answer = await ctx.elicit(message=message, schema=ApprovalRemember if rememberable else Approval)
    except Exception:
        return None, False
    if answer.action != "accept":
        return False, False
    approved = bool(getattr(answer.data, "approve", False))
    return approved, approved and bool(getattr(answer.data, "remember", False))


def build(session_factory=None) -> FastMCP:
    mcp = FastMCP("freedive", instructions=INSTRUCTIONS)
    state: dict = {}

    def session() -> Session:
        if "session" not in state:
            if "error" in state:
                raise SessionError(state["error"])
            try:
                platform = (session_factory or make_platform)()
            except PlatformError as exc:
                state["error"] = f"FreeDive cannot run here: {exc}"
                raise SessionError(state["error"]) from exc
            max_edge = int(os.environ.get("FREEDIVE_MAX_WIDTH", "1280") or 1280)
            state["session"] = Session(
                platform, max_edge=max_edge, drive_preapproved=os.environ.get("FREEDIVE_ALLOW_DRIVE") == "1"
            )
        return state["session"]

    @mcp.tool()
    async def status(ctx: Context) -> dict:
        """FreeDive's state: mode (dry-run or drive), whether Drive was approved, the kill switch,
        held keys, the platform backend, whether this client can show approval prompts, and the version.
        Call it first if unsure what works here."""
        info: dict = {"freedive": __version__, "python": sys.version.split()[0]}
        try:
            info["approval_prompts"] = bool(
                ctx.session.check_client_capability(ClientCapabilities(elicitation=ElicitationCapability()))
            )
        except Exception:
            info["approval_prompts"] = False
        try:
            info.update(session().status())
        except SessionError as exc:
            info["error"] = str(exc)
        return info

    @mcp.tool()
    async def observe(display: int | None = None, max_width: int | None = None) -> list:
        """Take a screenshot of one display (the one with the mouse pointer unless `display` is given).
        Returns JSON (seq, width, height, displays, cursor_in_screenshot, mode) and the JPEG.
        All coordinates for act are pixels of THIS screenshot. max_width: 320-2560, default 1280."""
        try:
            meta, jpeg = session().observe(display, max_width)
        except SessionError as exc:
            raise ValueError(str(exc)) from None
        return [
            TextContent(type="text", text=json.dumps(meta)),
            ImageContent(type="image", data=b64(jpeg), mimeType="image/jpeg"),
        ]

    @mcp.tool()
    async def act(lines: list[str], ctx: Context, observe_after: bool = True) -> list:
        """Run Freefall command lines in order, e.g. ["click 412 230", "type \\"hello\\"", "press return"].
        Coordinates are pixels of the last observe screenshot. Grammar: move X Y | click X Y [left|right|middle] [xN]
        | double X Y | drag X1 Y1 X2 Y2 | scroll X Y DX DY (DY>0 scrolls down) | type "text" | press KEY[+KEY]
        | hold KEY / release KEY | hold mouse / release mouse | wait MS | open "app, folder or https://url"
        | say/done/note "text". In dry-run nothing is sent: the result says what would happen.
        Each line passes Freefall's safety gate; risky ones ask the person first. The batch stops at the
        first refusal, if the person presses Esc twice, or touches the mouse or keyboard.
        With observe_after (default) a fresh screenshot comes back after the actions."""
        s = session()
        try:
            async with s.lock:
                result: ActResult = await s.act(lines, confirm=lambda message, remember: ask_person(ctx, message, remember))
        except SessionError as exc:
            raise ValueError(str(exc)) from None
        out: list = [TextContent(type="text", text=f"mode={s.mode}\n{result.text()}")]
        if observe_after and not s.paused:
            if result.executed and s.mode == "drive":
                await asyncio.sleep(0.35)  # let the screen redraw
            try:
                meta, jpeg = s.observe(s.shot.display.display_id if s.shot else None)
                out.append(TextContent(type="text", text=json.dumps(meta)))
                out.append(ImageContent(type="image", data=b64(jpeg), mimeType="image/jpeg"))
            except SessionError as exc:
                out.append(TextContent(type="text", text=f"(no screenshot: {exc})"))
        return out

    @mcp.tool()
    async def set_mode(mode: str, ctx: Context) -> dict:
        """Switch between "dry-run" (default: plans are checked and described, nothing is sent) and "drive"
        (real mouse and keyboard). Drive asks the person at this computer for approval once per session."""
        s = session()
        granted = False
        if mode == "drive" and not (s.drive_granted or s.drive_preapproved):
            answer, _ = await ask_person(
                ctx,
                "Let Claude use your real mouse and keyboard through FreeDive for this session? "
                "Press Esc twice at any time to stop it. Touching the mouse or keyboard pauses it.",
            )
            if answer is None:
                raise ValueError(
                    "Drive needs the person's approval, and this client cannot show an approval prompt. "
                    "They can pre-approve Drive by setting FREEDIVE_ALLOW_DRIVE=1 before starting Claude Code"
                )
            if not answer:
                raise ValueError("the person declined Drive mode; FreeDive stays in dry-run")
            granted = True
        try:
            return s.set_mode(mode, granted)
        except SessionError as exc:
            raise ValueError(str(exc)) from None

    @mcp.tool()
    async def stop() -> dict:
        """Stop: release any held keys or mouse buttons and go back to dry-run. Observe again to continue."""
        return session().stop()

    return mcp


def run() -> None:
    build().run()
