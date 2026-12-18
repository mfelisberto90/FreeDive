"""The FreeDive session: look at the screen, then act on what was seen.

Every line Claude sends goes through, in order:
1. Freefall's parser (`freefall.commands.parse_line`), against the size of
   the screenshot Claude last saw: coordinates outside it are refused;
2. Freefall's safety gate (`freefall.safety.gate.SafetyGate`, offline
   heuristic): deny stops the batch, confirm asks the person (MCP
   elicitation), allow runs;
3. Freefall's event planner (`freefall.act.events.plan_events`), which turns
   screenshot pixels into screen coordinates and one command into OS events;
4. the platform backend, only in Drive mode. Dry-run reports the events.

Between events the session checks the kill switch (Esc twice) and whether the
person touched the mouse or keyboard. Either stops the batch; acting again
needs a fresh screenshot.

Focus guard: the session remembers which window its actions go to (the one in
front at the last screenshot, then whatever its own clicks bring forward).
Before every event, if another window took the front (a chat app updating, a
notification, the approval prompt itself), it brings the target back; if it
cannot, it stops rather than click or type into the wrong window.
"""

from __future__ import annotations

import asyncio
import base64
import threading
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from freefall.act.events import HeldState, plan_events, release_all
from freefall.act.mapping import Mapping
from freefall.capture.gate import encode_jpeg
from freefall.commands import Command, Rejected, parse_line
from freefall.safety.gate import SafetyGate, Verdict
from freefall.safety.killswitch import KillSwitch
from freefall.types import DisplayGeometry

from .platforms import Platform

MODES = ("dry-run", "drive")
MAX_LINES = 25
FRAME_MAX_AGE_S = 180.0
DEFAULT_MAX_EDGE = 1280
FOCUS_SETTLE_S = 0.25
POINTER_FOCUS_VERBS = {"click", "double", "drag", "hold", "release"}
KEY_EVENTS = {"key_down", "key_up", "unicode"}
INPUT_VERBS = {"move", "click", "double", "drag", "scroll", "type", "press", "hold", "release", "wait"}
NOTE_VERBS = {"say", "done", "note"}
# Parsed by Freefall but not something this engine can do; the reason is
# returned so Claude picks another way.
UNSUPPORTED = {
    "inspect": "inspect is not needed here: call observe again (optionally with a smaller max_width)",
    "copy": "copy is not supported: select the content and press control+c instead",
    "point": "the pointer lane (point \"...\") is not available: use click X Y",
    "point_at": "guide drawings are not available in FreeDive",
    "task": "task lists are not used in FreeDive",
}

# confirm(message, rememberable) -> (approved, remember). approved is None when
# the client cannot ask the person; remember is the person's "don't ask again
# this session", honoured only for REMEMBERABLE reasons.
Confirm = Callable[[str, bool], Awaitable[tuple[bool | None, bool]]]
# Low-stakes confirmations the person may silence for the session. Freefall's
# gate asks before typing text with a space or a line feed when it cannot see
# which element has focus (a space presses a focused button). FreeDive never
# knows the focused element, so without this every sentence typed would ask.
REMEMBERABLE = {"the focused element is unknown"}


class SessionError(ValueError):
    """Refused with a reason Claude can act on."""


@dataclass
class Shot:
    seq: int
    at: float
    display: DisplayGeometry
    mapping: Mapping
    width: int
    height: int
    jpeg: bytes

    def meta(self, displays: list[DisplayGeometry], cursor: tuple[int, int] | None) -> dict:
        return {
            "seq": self.seq,
            "width": self.width,
            "height": self.height,
            "display": self.display.display_id,
            "displays": [
                {
                    "display": d.display_id,
                    "size": [int(d.width_pt), int(d.height_pt)],
                    "origin": [int(d.x), int(d.y)],
                    "primary": d.is_main,
                }
                for d in displays
            ],
            "cursor_in_screenshot": list(cursor) if cursor else None,
        }


@dataclass
class ActResult:
    lines: list[str] = field(default_factory=list)
    executed: int = 0
    stopped: str | None = None

    def text(self) -> str:
        out = list(self.lines)
        if self.stopped:
            out.append(f"STOPPED: {self.stopped}")
        return "\n".join(out)


class Session:
    def __init__(self, platform: Platform, *, max_edge: int = DEFAULT_MAX_EDGE, drive_preapproved: bool = False):
        self.platform = platform
        self.max_edge = max_edge
        self.mode = "dry-run"
        self.drive_preapproved = drive_preapproved
        self.drive_granted = False
        self.shot: Shot | None = None
        self.seq = 0
        self.held = HeldState()
        self.dry_held = HeldState()
        self.gate = SafetyGate(None, platform=platform.gate_platform)
        self.killswitch = KillSwitch()
        self.paused: str | None = None
        self.remembered: set[str] = set()
        self.took_over_at: float | None = None
        self.act_started = 0.0
        # The window actions go to (see the module docstring); None: unknown.
        self.focus: int | None = None
        self.focus_title = ""
        # Voice (voice.Voice) once the person allowed it; `say` lines are spoken then.
        self.voice = None
        self.speak_replies = False
        # True while FreeDive itself presses the talk key combination.
        self.pressing_talk_key = False
        # First-use permissions form: asked once per session.
        self.onboarded = False
        self.onboard_tries = 0
        self.acting = False
        self.lock = asyncio.Lock()
        self._release_lock = threading.Lock()
        self.monitor = platform.start_monitor(self.killswitch, self._user_input, self._killed)

    # -- callbacks from the monitor thread ------------------------------------
    def _user_input(self, kind: str, keycode, at: float) -> None:
        if self.acting:
            self.took_over_at = at

    def _killed(self) -> None:
        self.paused = "Esc pressed twice: everything stopped and FreeDive is back in dry-run"
        self.mode = "dry-run"
        self.drive_granted = False
        self.remembered.clear()
        self._release_held()

    def halt(self, reason: str) -> None:
        """Stop now (a spoken stop word): the batch ends at the next event,
        held input is released, and acting again needs a fresh screenshot.
        Unlike Esc twice, Drive stays approved."""
        self.paused = reason
        self._release_held()

    def _release_held(self) -> list[str]:
        with self._release_lock:
            events = release_all(self.held)
            for e in events:
                try:
                    self.platform.post(e)
                except Exception:
                    pass
            return [e.describe() for e in events]

    # -- tools --------------------------------------------------------------
    def status(self) -> dict:
        return {
            "mode": self.mode,
            "drive_granted": self.drive_granted or self.drive_preapproved,
            "paused": self.paused,
            "kill_switch": "Esc twice within 1 s" if not self.monitor.error else f"UNAVAILABLE: {self.monitor.error}",
            "last_screenshot": self.shot.seq if self.shot else None,
            "held": self.held.describe(),
            "platform": self.platform.describe(),
            "max_width": self.max_edge,
            "voice": self.voice.status() if self.voice else None,
            "typing_without_asking": "the focused element is unknown" in self.remembered,
        }

    def _pick_display(self, wanted: int | None) -> tuple[DisplayGeometry, list[DisplayGeometry]]:
        displays = self.platform.displays()
        if not displays:
            raise SessionError("no display found")
        if wanted is not None:
            for d in displays:
                if d.display_id == wanted:
                    return d, displays
            raise SessionError(f"no display {wanted}; displays: {[d.display_id for d in displays]}")
        cx, cy = self.platform.cursor()
        for d in displays:
            if d.x <= cx < d.x + d.width_pt and d.y <= cy < d.y + d.height_pt:
                return d, displays
        return next((d for d in displays if d.is_main), displays[0]), displays

    def _note_focus(self) -> None:
        self.focus = self.platform.active_window()
        self.focus_title = self.platform.window_title(self.focus) if self.focus else ""

    def _restore_focus(self) -> str | None:
        """None when the target window is in front (again); else the reason to stop."""
        if self.focus is None:
            return None
        current = self.platform.active_window()
        if current == self.focus:
            return None
        if self.platform.activate(self.focus):
            for _ in range(8):
                time.sleep(FOCUS_SETTLE_S / 4)
                if self.platform.active_window() == self.focus:
                    return None
        thief = self.platform.window_title(current) if current else "another window"
        return (
            f"{thief!r} came to the front and FreeDive could not bring {self.focus_title or 'the target window'!r} "
            "back, so it stopped instead of acting on the wrong window. Observe again"
        )

    def observe(self, display: int | None = None, max_width: int | None = None) -> tuple[dict, bytes]:
        edge = max(320, min(int(max_width or self.max_edge), 2560))
        if self.mode == "drive" and self.focus is not None and not self.paused:
            # Something may have jumped in front since the last action (a chat
            # window that updates, a notification): put the target back first,
            # so the screenshot shows what the next actions will reach.
            self._restore_focus()
        d, displays = self._pick_display(display)
        img = self.platform.grab(d, edge)
        jpeg = encode_jpeg(img, 75)
        self.seq += 1
        mapping = Mapping(img.width, img.height, d.x, d.y, d.width_pt, d.height_pt, d.display_id)
        self.shot = Shot(self.seq, time.monotonic(), d, mapping, img.width, img.height, jpeg)
        if self.paused or self.killswitch.stopped:
            # A fresh look at the screen is what resuming needs.
            self.paused = None
            self.killswitch = KillSwitch()
            self.monitor.killswitch = self.killswitch
        cx, cy = self.platform.cursor()
        cursor = mapping.to_shot(cx, cy)
        self._note_focus()
        meta = self.shot.meta(displays, cursor)
        meta["mode"] = self.mode
        meta["window_in_front"] = self.focus_title or None
        return meta, jpeg

    def set_mode(self, mode: str, granted: bool) -> dict:
        if mode not in MODES:
            raise SessionError(f"mode is one of {', '.join(MODES)}")
        if mode == "drive":
            if self.monitor.error:
                raise SessionError(f"Drive needs the kill switch, which is unavailable: {self.monitor.error}")
            if not (granted or self.drive_preapproved or self.drive_granted):
                raise SessionError("Drive was not approved by the person at this computer")
            self.drive_granted = True
        self.mode = mode
        self.gate = SafetyGate(None, platform=self.platform.gate_platform)
        return {"mode": self.mode}

    def stop(self) -> dict:
        released = self._release_held()
        self.dry_held = HeldState()
        self.mode = "dry-run"
        self.remembered.clear()
        self.paused = "stopped: call observe before acting again"
        return {"stopped": True, "mode": self.mode, "released": released}

    async def act(self, lines: list[str], confirm: Confirm) -> ActResult:
        if self.acting:
            raise SessionError("another act is still running")
        if not lines:
            raise SessionError("act needs at least one command line")
        if len(lines) > MAX_LINES:
            raise SessionError(f"at most {MAX_LINES} lines per act; split the plan and observe in between")
        if self.paused:
            raise SessionError(f"{self.paused}. Call observe to look at the screen again")
        shot = self.shot
        if shot is None:
            raise SessionError("no screenshot yet: call observe first, then use its pixel coordinates")
        if time.monotonic() - shot.at > FRAME_MAX_AGE_S:
            raise SessionError("the last screenshot is too old: call observe again")
        live = self.mode == "drive"
        held = self.held if live else self.dry_held
        result = ActResult()
        self.acting, self.took_over_at = True, None
        self.act_started = time.monotonic()
        try:
            for i, line in enumerate(lines):
                parsed = parse_line(line, width=shot.width, height=shot.height, index=i)
                if parsed is None:
                    result.lines.append(f"skip: {line!r} is not a command")
                    continue
                if isinstance(parsed, Rejected):
                    result.stopped = f"line {i + 1} rejected: {parsed.reason}"
                    break
                stop = await self._one(parsed, held, live, shot, result, confirm)
                if stop:
                    result.stopped = stop
                    break
        finally:
            self.acting = False
        if result.stopped and (self.killswitch.stopped or self.took_over_at):
            self.paused = result.stopped
        return result

    async def _one(self, cmd: Command, held, live, shot, result: ActResult, confirm: Confirm) -> str | None:
        verb = cmd.verb
        if verb in NOTE_VERBS:
            text = cmd.args.get("text", "")
            spoken = verb in ("say", "done") and self.speak_replies and _speak(text)
            result.lines.append(f"{verb}: {text}" + (" (spoken)" if spoken else ""))
            return None
        if verb in UNSUPPORTED or verb.startswith("el_") or (verb not in INPUT_VERBS and verb != "open"):
            reason = UNSUPPORTED.get(verb, f"{verb} is not supported by FreeDive")
            return f"{cmd.raw}: {reason}"
        if verb == "type" and len(cmd.args["text"]) > self.platform.max_type_chars:
            return f"type text is longer than {self.platform.max_type_chars} characters: split it"
        self.gate.held = set(held.keys)
        verdict: Verdict = await self.gate.check(cmd)
        if verdict.action == "deny":
            return f"{cmd.raw}: denied by the safety gate ({verdict.reason})"
        if verdict.action == "confirm":
            if not live:
                result.lines.append(f"would ask first: {cmd.raw} ({verdict.reason})")
            elif verdict.reason in self.remembered:
                pass  # the person said not to ask again for this, this session
            else:
                rememberable = verdict.reason in REMEMBERABLE
                answer, remember = await confirm(
                    f"FreeDive wants to run `{cmd.raw}` on your computer ({verdict.reason}). Allow it?", rememberable
                )
                if answer is None:
                    return (
                        f"{cmd.raw}: needs your approval ({verdict.reason}) but this client cannot show an approval "
                        "prompt. Ask the person to do this step themselves"
                    )
                if not answer:
                    return f"{cmd.raw}: the person declined ({verdict.reason})"
                if remember and rememberable:
                    self.remembered.add(verdict.reason)
                # Answering the prompt took the person's mouse or keyboard and
                # usually the focus: that is not taking over the agent.
                self.took_over_at = None
                self.act_started = time.monotonic()
        if verb == "open":
            before = self.platform.active_window() if live else None
            try:
                result.lines.append(self.platform.open(cmd.args["text"], live))
            except ValueError as exc:
                return f"{cmd.raw}: {exc}"
            if live:
                # The opened app comes to the front when it is ready: that is the new target.
                for _ in range(40):
                    await asyncio.sleep(0.1)
                    if self.platform.active_window() not in (before, None):
                        break
                self._note_focus()
            result.executed += 1
            return None
        try:
            events = plan_events(cmd, shot.mapping, held)
        except (KeyError, ValueError) as exc:
            return f"{cmd.raw}: {exc}"
        if not live:
            described = "; ".join(describe(e) for e in events) or "no input"
            result.lines.append(f"would: {cmd.raw} -> {described}")
            return None
        self.pressing_talk_key = self._is_talk_key(cmd)
        try:
            return await self._post_events(cmd, events, result, verb)
        finally:
            self.pressing_talk_key = False

    def _is_talk_key(self, cmd: Command) -> bool:
        if self.voice is None or cmd.verb not in ("press", "hold"):
            return False
        names = {"control": "control", "alt": "option", "shift": "shift", "super": "cmd"}
        keys = set(cmd.args.get("keys") or [cmd.args.get("key")])
        hk = self.voice.hotkey
        return hk.key in keys and {names[m] for m in hk.mods} <= keys

    async def _post_events(self, cmd: Command, events, result: ActResult, verb: str) -> str | None:
        for n, e in enumerate(events):
            if self.killswitch.stopped:
                return self.paused or "Esc pressed twice"
            if self.paused:  # a spoken stop word
                return self.paused
            if self.took_over_at and self.took_over_at >= self.act_started:
                self._release_held()
                return "you used the mouse or keyboard, so FreeDive paused. Observe again to continue"
            # At the start of a command and before every key: never in the middle
            # of a click or drag, where the click itself may change the window.
            if e.kind != "sleep" and (n == 0 or e.kind in KEY_EVENTS):
                lost = await asyncio.to_thread(self._restore_focus)
                if lost:
                    self._release_held()
                    return f"{cmd.raw}: {lost}"
            try:
                await asyncio.to_thread(self.platform.post, e)
            except Exception as exc:
                self._release_held()
                return f"{cmd.raw}: input failed ({exc})"
        if verb in POINTER_FOCUS_VERBS:
            # A click may bring another window forward on purpose: follow it.
            await asyncio.sleep(0.15)
            self._note_focus()
        result.lines.append(f"ok: {cmd.raw}")
        result.executed += 1
        return None


def _speak(text: str) -> bool:
    from .voice import speak

    return speak(text)


def describe(e) -> str:
    """An OSEvent in words. Keys by name: Freefall's own description shows
    macOS key codes, which mean nothing on Linux or Windows."""
    if e.kind in {"key_down", "key_up"}:
        return f"{e.kind}({e.key})"
    if e.kind in {"mouse_down", "mouse_up"}:
        where = "pointer" if e.x is None or e.y is None else f"{e.x:.0f},{e.y:.0f}"
        return f"{e.kind}({where} {e.button})"
    if e.kind in {"mouse_move", "mouse_drag"}:
        return f"{e.kind}({e.x:.0f},{e.y:.0f})"
    if e.kind == "scroll":
        return f"scroll({e.x:.0f},{e.y:.0f} lines down={-e.dy} right={-e.dx})"
    return e.describe()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")
