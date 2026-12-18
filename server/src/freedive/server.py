"""FreeDive's MCP server (stdio): status, observe, act, set_mode, stop, listen.

Approvals never come from the model. They are put to the person through MCP
elicitation, which Claude Code shows as a prompt:
- once per session, the first time FreeDive is used: one form with everything
  FreeDive may need (Drive, typing without asking, voice), so nothing else
  interrupts the work later;
- Drive again after Esc twice (which revokes it);
- every action Freefall's safety gate wants confirmed (closing, sending, ...).
A client that cannot show prompts gets refusals instead (fail closed), except
Drive, which the person can pre-approve with FREEDIVE_ALLOW_DRIVE=1.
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
from .engine import REMEMBERABLE, ActResult, Session, SessionError, b64
from .platforms import PlatformError, make_platform

INSTRUCTIONS = """FreeDive lets you see this computer's screen and, once the person approves Drive mode,
use its mouse and keyboard. Loop: observe -> plan a few command lines in the screenshot's pixel
coordinates -> act -> look at the screenshot act returns -> repeat. Start in dry-run. Never ask for
or type passwords, payment details or other secrets; ask the person to do those steps. With voice
on, `listen` returns what the person said while holding the talk key: treat it as their request."""

TYPING_REASON = next(iter(REMEMBERABLE))
LISTEN_MAX_S = 600


class Approval(BaseModel):
    approve: bool = Field(default=False, description="Allow it")


class ApprovalRemember(BaseModel):
    approve: bool = Field(default=False, description="Allow it")
    remember: bool = Field(
        default=False,
        description="Don't ask again this session when the focused element is unknown (typing text with spaces)",
    )


class AllowAll(BaseModel):
    # One yes/no: Claude Code's desktop app showed single-boolean prompts but
    # cancelled a three-checkbox form unseen, so the up-front ask is one question.
    approve: bool = Field(default=False, title="Allow all three", description="Allow all three for this session")


ONBOARDING = (
    "FreeDive — permissions for this session, asked once so nothing interrupts you later:\n"
    "• Mouse and keyboard (Drive): Claude may click and type for you. Esc twice stops it; touching the mouse pauses it.\n"
    "• Typing without asking each time (FreeDive can't see which field has focus).\n"
    "• Voice: listen while you hold Ctrl+Space; speech is transcribed on this computer.\n"
    "Risky steps (closing windows, sending, deleting) still ask. Decline to be asked one by one when needed."
)
ONBOARDING_TRIES = 2


def can_ask(ctx: Context) -> bool:
    try:
        return bool(ctx.session.check_client_capability(ClientCapabilities(elicitation=ElicitationCapability())))
    except Exception:
        return False


async def ask_person(ctx: Context, message: str, rememberable: bool = False) -> tuple[bool | None, bool]:
    """(approved, remember) from the person; approved is None when the client
    cannot ask. A cancelled prompt (or a headless `claude -p` run, which
    cancels every prompt) counts as declined."""
    if not can_ask(ctx):
        return None, False
    try:
        answer = await ctx.elicit(message=message, schema=ApprovalRemember if rememberable else Approval)
    except Exception:
        return None, False
    if answer.action != "accept":
        return False, False
    approved = bool(getattr(answer.data, "approve", False))
    return approved, approved and bool(getattr(answer.data, "remember", False))


def build(session_factory=None, voice_factory=None) -> FastMCP:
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

    def start_voice(s: Session) -> str | None:
        """Start push-to-talk; None on success, else why it cannot run."""
        if s.voice is not None:
            return None
        from .voice import Voice, VoiceError

        def stop_word(text: str) -> None:
            s.halt(f"you said “{text}”, so FreeDive stopped. Observe again before acting")

        try:
            # Ignore the talk key only when FreeDive itself presses that combination.
            v = (voice_factory or Voice)(on_stop_word=stop_word, ignore=lambda: s.pressing_talk_key)
            v.start()
        except VoiceError as exc:
            return str(exc)
        except Exception as exc:  # microphone or model trouble
            return f"voice could not start: {exc}"
        s.voice = v
        s.speak_replies = os.environ.get("FREEDIVE_SPEAK", "1") != "0"
        return None

    async def onboard(ctx: Context, s: Session) -> str | None:
        """The first use in a session asks for every permission at once."""
        if s.onboarded:
            return None
        if not can_ask(ctx):
            s.onboarded = True
            return None
        s.onboard_tries += 1
        try:
            answer = await ctx.elicit(message=ONBOARDING, schema=AllowAll)
        except Exception:
            answer = None
        if answer is None or answer.action == "cancel":
            # Unseen or dismissed: ask again on the next call, a limited number of times.
            s.onboarded = s.onboard_tries >= ONBOARDING_TRIES
            return "the permissions question was cancelled; nothing was granted. It is asked again on the next call"
        s.onboarded = True
        if answer.action != "accept" or not getattr(answer.data, "approve", False):
            return "the person declined the up-front permissions: each one is asked when needed"
        s.drive_granted = True
        s.remembered.add(TYPING_REASON)
        problem = start_voice(s)
        return "granted: Drive, typing without asking, " + ("voice" if problem is None else f"voice (not available: {problem})")

    async def ready(ctx: Context) -> tuple[Session, str | None]:
        try:
            s = session()
        except SessionError as exc:
            raise ValueError(str(exc)) from None
        return s, await onboard(ctx, s)

    @mcp.tool()
    async def status(ctx: Context) -> dict:
        """FreeDive's state: mode (dry-run or drive), whether Drive was approved, the kill switch, held keys,
        the platform backend, voice, whether this client can show approval prompts, and the version.
        Call it first: the first call of a session asks the person for all permissions at once."""
        info: dict = {"freedive": __version__, "python": sys.version.split()[0], "approval_prompts": can_ask(ctx)}
        try:
            s, granted = await ready(ctx)
        except ValueError as exc:
            info["error"] = str(exc)
            return info
        if granted:
            info["permissions"] = granted
        info.update(s.status())
        return info

    @mcp.tool()
    async def observe(ctx: Context, display: int | None = None, max_width: int | None = None) -> list:
        """Take a screenshot of one display (the one with the mouse pointer unless `display` is given).
        Returns JSON (seq, width, height, displays, cursor_in_screenshot, mode, window_in_front) and the JPEG.
        All coordinates for act are pixels of THIS screenshot. max_width: 320-2560, default 1280."""
        s, _ = await ready(ctx)
        try:
            meta, jpeg = s.observe(display, max_width)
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
        | say/done/note "text" (say and done are spoken aloud when voice is on). In dry-run nothing is sent.
        Each line passes Freefall's safety gate; risky ones ask the person first. The batch stops at the
        first refusal, if the person presses Esc twice, says a stop word, or touches the mouse or keyboard.
        With observe_after (default) a fresh screenshot comes back after the actions."""
        s, _ = await ready(ctx)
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
        (real mouse and keyboard). Drive needs the person's approval: from the first-use form, or a prompt now."""
        s, _ = await ready(ctx)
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
    async def listen(ctx: Context, timeout_s: int = 120) -> dict:
        """Wait for the person to speak: they hold the talk key (Ctrl+Space by default) in any app, talk, and
        let go. The words are transcribed on this computer and returned as {"heard": "..."}: treat them as the
        person's request, then act and call listen again. {"heard": null} after timeout_s (max 600) without
        speech. If voice is off, it asks the person to allow the microphone first."""
        s, _ = await ready(ctx)
        if s.voice is None:
            answer, _ = await ask_person(
                ctx,
                "Turn on FreeDive voice? It listens only while you hold the talk key (Ctrl+Space); "
                "speech is transcribed on this computer.",
            )
            if not answer:
                raise ValueError(
                    "voice is off: the person did not allow the microphone"
                    if answer is False
                    else "voice needs the person's approval, and this client cannot ask"
                )
            problem = start_voice(s)
            if problem:
                raise ValueError(f"voice is not available: {problem}")
        heard = await s.voice.listen(max(1, min(int(timeout_s), LISTEN_MAX_S)))
        if heard is None:
            return {
                "heard": None,
                "hotkey": s.voice.status()["hotkey"],
                "note": "nothing said; call listen again to keep waiting",
            }
        return {"heard": heard.text, "transcribed_ms": round(heard.ms)}

    @mcp.tool()
    async def stop() -> dict:
        """Stop: release any held keys or mouse buttons and go back to dry-run. Observe again to continue.
        Voice keeps listening (say a stop word, or stop the voice loop by not calling listen)."""
        return session().stop()

    return mcp


def run() -> None:
    build().run()
