"""Linux on X11: mss for the screen, XTest for input, polling for Esc twice.

Freefall's own Linux client (Rust) covers capture and Background mode, but its
headless binary refuses Drive and ends after one request, and Freefall's
Python brain only captures on macOS and Windows. This backend fills that gap
for FreeDive. It speaks Freefall's OSEvent, so every command still goes
through Freefall's parser, safety gate and event planner first.

Wayland sessions are refused: XTest there reaches only XWayland windows and
the screen cannot be read without the portal.
"""

from __future__ import annotations

import os
import threading
import time

from freefall.act.events import OSEvent
from freefall.capture.backends import MSSBackend
from freefall.types import DisplayGeometry

from .. import opener
from .base import Monitor, Platform, PlatformError

# Freefall key names (act/keys.py) -> X keysym names.
KEYSYM_NAMES = {
    "return": "Return",
    "tab": "Tab",
    "space": "space",
    "delete": "BackSpace",
    "forwarddelete": "Delete",
    "escape": "Escape",
    "home": "Home",
    "end": "End",
    "pageup": "Prior",
    "pagedown": "Next",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
    "help": "Help",
    "capslock": "Caps_Lock",
    "cmd": "Super_L",
    "rightcmd": "Super_R",
    "shift": "Shift_L",
    "rightshift": "Shift_R",
    "option": "Alt_L",
    "rightoption": "Alt_R",
    "control": "Control_L",
    "rightcontrol": "Control_R",
    "fn": None,  # no X keysym: the keyboard handles Fn itself
}
for _n in range(1, 13):
    KEYSYM_NAMES[f"f{_n}"] = f"F{_n}"
# XF86 media keys (X11/XF86keysym.h).
MEDIA_KEYSYMS = {"volumeup": 0x1008FF13, "volumedown": 0x1008FF11, "mute": 0x1008FF12}
BUTTONS = {"left": 1, "middle": 2, "right": 3}
SCROLL = {"up": 4, "down": 5, "left": 6, "right": 7}
TYPE_GAP_S = 0.006


def char_keysym(ch: str) -> int:
    """The keysym that types `ch`: Latin-1 keysyms equal their code point,
    everything else is the Unicode keysym range (0x01000000 + code point)."""
    code = ord(ch)
    if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF:
        return code
    return 0x01000000 | code


def session_problem(env=os.environ) -> str | None:
    """A plain-words reason this session cannot be driven, or None."""
    kind = (env.get("XDG_SESSION_TYPE") or "").lower()
    if kind == "wayland" or env.get("WAYLAND_DISPLAY"):
        return (
            "this is a Wayland session. FreeDive drives X11 only for now: log out, pick the X11 or Xorg "
            "session on the login screen (for example 'Cinnamon', 'Ubuntu on Xorg' or 'Plasma (X11)'), and log in again"
        )
    if not env.get("DISPLAY"):
        return "no graphical session (DISPLAY is not set). Run Claude Code from a terminal inside your desktop session"
    return None


class X11Platform(Platform):
    name = "x11-xtest"
    gate_platform = "linux"

    def __init__(self) -> None:
        super().__init__()
        problem = session_problem()
        if problem:
            raise PlatformError(problem)
        try:
            from Xlib import X, XK, display
            from Xlib.ext import xtest
        except ImportError as exc:  # pragma: no cover - installed with the package
            raise PlatformError(f"python-xlib is missing ({exc}); run the FreeDive installer again") from exc
        self.X, self.XK, self.xtest = X, XK, xtest
        try:
            self.d = display.Display()
        except Exception as exc:
            raise PlatformError(f"cannot connect to the X server on {os.environ.get('DISPLAY')}: {exc}") from exc
        if not self.d.has_extension("XTEST"):
            raise PlatformError("the X server has no XTEST extension, so input cannot be sent")
        self.root = self.d.screen().root
        self._capture = MSSBackend()
        self._spare: int | None = None
        self._display_name = os.environ.get("DISPLAY", "")

    # -- screen -------------------------------------------------------------
    def displays(self) -> list[DisplayGeometry]:
        import mss

        primary = self._primary_origin()
        out = []
        with mss.MSS() as sct:
            for i, m in enumerate(sct.monitors[1:], start=1):
                is_main = primary == (m["left"], m["top"]) if primary else i == 1
                out.append(
                    DisplayGeometry(i, float(m["left"]), float(m["top"]), float(m["width"]), float(m["height"]), 1.0, is_main)
                )
        return out

    def _primary_origin(self) -> tuple[int, int] | None:
        try:
            out = self.root.xrandr_get_output_primary().output
            if not out:
                return None
            info = self.d.xrandr_get_output_info(out, 0)
            if not info.crtc:
                return None
            crtc = self.d.xrandr_get_crtc_info(info.crtc, 0)
            return (crtc.x, crtc.y)
        except Exception:
            return None

    def grab(self, display: DisplayGeometry, max_edge: int):
        return self._capture.grab(display, max_edge)

    def cursor(self) -> tuple[float, float]:
        p = self.root.query_pointer()
        return float(p.root_x), float(p.root_y)

    # -- keys ---------------------------------------------------------------
    def _keysym_for_key(self, key: str) -> int:
        if key in MEDIA_KEYSYMS:
            return MEDIA_KEYSYMS[key]
        if key in KEYSYM_NAMES:
            name = KEYSYM_NAMES[key]
            if name is None:
                raise ValueError(f"the {key} key cannot be sent on Linux")
            sym = self.XK.string_to_keysym(name)
        elif len(key) == 1:
            sym = char_keysym(key)
        else:
            sym = self.XK.string_to_keysym(key)
        if not sym:
            raise ValueError(f"unknown key {key!r}")
        return sym

    def _keycode(self, sym: int) -> tuple[int, bool]:
        """(keycode, needs shift) for a keysym on the current layout. Falls back
        to a spare keycode remapped to the keysym, as xdotool does."""
        best = None
        for code, index in self.d.keysym_to_keycodes(sym):
            if index == 0:
                return code, False
            if index == 1 and best is None:
                best = (code, True)
        if best:
            return best
        return self._remap(sym), False

    def _remap(self, sym: int) -> int:
        if self._spare is None:
            first = self.d.display.info.min_keycode
            count = self.d.display.info.max_keycode - first + 1
            mapping = self.d.get_keyboard_mapping(first, count)
            for i, syms in enumerate(mapping):
                if not any(syms):
                    self._spare = first + i
                    break
            if self._spare is None:
                raise ValueError("no free keycode to type this character")
        self.d.change_keyboard_mapping(self._spare, [(sym, sym)])
        self.d.sync()
        time.sleep(0.02)  # let clients see MappingNotify before the key arrives
        return self._spare

    def _unmap_spare(self) -> None:
        if self._spare is not None:
            self.d.change_keyboard_mapping(self._spare, [(0, 0)])
            self.d.sync()

    def _key(self, code: int, down: bool) -> None:
        self.xtest.fake_input(self.d, self.X.KeyPress if down else self.X.KeyRelease, code)

    def _shift_code(self) -> int:
        return self.d.keysym_to_keycode(self.XK.string_to_keysym("Shift_L"))

    def _tap_keysym(self, sym: int) -> None:
        code, shift = self._keycode(sym)
        if shift:
            self._key(self._shift_code(), True)
        self._key(code, True)
        self._key(code, False)
        if shift:
            self._key(self._shift_code(), False)
        self.d.sync()
        if code == self._spare:
            time.sleep(0.02)
            self._unmap_spare()

    def _type(self, text: str) -> None:
        for ch in text:
            if ch == "\n":
                self._tap_keysym(self.XK.string_to_keysym("Return"))
            elif ch == "\t":
                self._tap_keysym(self.XK.string_to_keysym("Tab"))
            else:
                self._tap_keysym(char_keysym(ch))
            time.sleep(TYPE_GAP_S)

    # -- input --------------------------------------------------------------
    def _move(self, x: float, y: float) -> None:
        self.xtest.fake_input(self.d, self.X.MotionNotify, x=int(round(x)), y=int(round(y)), root=self.root)

    def _post(self, e: OSEvent) -> None:
        X = self.X
        if e.kind == "sleep":
            time.sleep(e.ms / 1000.0)
            return
        if e.kind in {"mouse_move", "mouse_drag"}:
            self._move(e.x, e.y)
        elif e.kind in {"mouse_down", "mouse_up"}:
            if e.x is not None and e.y is not None:
                self._move(e.x, e.y)
            if e.button not in BUTTONS:
                raise ValueError(f"unknown mouse button {e.button!r}")
            self.xtest.fake_input(self.d, X.ButtonPress if e.kind == "mouse_down" else X.ButtonRelease, BUTTONS[e.button])
        elif e.kind == "scroll":
            if e.x is not None and e.y is not None:
                self._move(e.x, e.y)
            # OSEvent deltas are CGEvent line units: dy negative = down,
            # dx positive = left (freefall/act/events.py).
            presses = []
            if e.dy:
                presses += [SCROLL["down" if e.dy < 0 else "up"]] * abs(e.dy)
            if e.dx:
                presses += [SCROLL["left" if e.dx > 0 else "right"]] * abs(e.dx)
            for button in presses:
                self.xtest.fake_input(self.d, X.ButtonPress, button)
                self.xtest.fake_input(self.d, X.ButtonRelease, button)
                self.d.sync()
                time.sleep(0.01)
        elif e.kind in {"key_down", "key_up"}:
            code, shift = self._keycode(self._keysym_for_key(e.key or ""))
            down = e.kind == "key_down"
            if shift and down:
                self._key(self._shift_code(), True)
            self._key(code, down)
            if shift and not down:
                self._key(self._shift_code(), False)
        elif e.kind == "unicode":
            self._type(e.text or "")
        else:
            raise ValueError(f"unsupported event {e.kind}")
        self.d.sync()

    # -- windows ------------------------------------------------------------
    def _atom(self, name: str) -> int:
        return self.d.intern_atom(name)

    def active_window(self) -> int | None:
        with self._post_lock:
            try:
                prop = self.root.get_full_property(self._atom("_NET_ACTIVE_WINDOW"), self.X.AnyPropertyType)
            except Exception:
                return None
        if not prop or not prop.value:
            return None
        return int(prop.value[0]) or None

    def window_title(self, window: int) -> str:
        with self._post_lock:
            try:
                win = self.d.create_resource_object("window", window)
                prop = win.get_full_property(self._atom("_NET_WM_NAME"), self._atom("UTF8_STRING"))
                if not prop:
                    prop = win.get_full_property(self.X.WM_NAME, self.X.AnyPropertyType)
            except Exception:
                return ""
        if not prop:
            return ""
        value = prop.value
        return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)

    def activate(self, window: int) -> bool:
        """Ask the window manager to bring `window` to the front, as a pager or
        taskbar does (EWMH _NET_ACTIVE_WINDOW, source indication 2)."""
        from Xlib.protocol import event

        with self._post_lock:
            try:
                win = self.d.create_resource_object("window", window)
                message = event.ClientMessage(
                    window=win,
                    client_type=self._atom("_NET_ACTIVE_WINDOW"),
                    data=(32, [2, self.X.CurrentTime, 0, 0, 0]),
                )
                mask = self.X.SubstructureRedirectMask | self.X.SubstructureNotifyMask
                self.root.send_event(message, event_mask=mask)
                self.d.flush()
                return True
            except Exception:
                return False

    # -- monitor ------------------------------------------------------------
    def start_monitor(self, killswitch, on_user_input, on_kill) -> Monitor:
        return _PollingMonitor(self, killswitch, on_user_input, on_kill).start()

    def open(self, target: str, live: bool) -> str:
        resolved = opener.resolve(target, _apps)
        if not live:
            return f"would open {resolved.label}"
        opener.launch(resolved)
        return f"opened {resolved.label}"

    def describe(self) -> dict:
        return {"backend": self.name, "session": "x11", "display": self._display_name}


_apps = opener.AppIndex()


class _PollingMonitor(Monitor):
    """Polls the keyboard and pointer state on its own X connection.

    X11 offers no listen-only hook that tells our injected events apart from
    the user's, so the platform marks the time it injects (`injecting_until`)
    and the monitor ignores what changes meanwhile. Esc pressed twice within
    one second trips the kill switch; any other key, button or pointer move
    counts as the user taking over.
    """

    POLL_S = 0.012

    def __init__(self, platform: X11Platform, killswitch, on_user_input, on_kill):
        super().__init__(killswitch)
        self.platform = platform
        self.on_user_input = on_user_input
        self.on_kill = on_kill
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> "_PollingMonitor":
        from Xlib import XK, display

        try:
            self.d = display.Display()
        except Exception as exc:
            self.error = f"input monitor could not connect to X: {exc}"
            return self
        self.esc = self.d.keysym_to_keycode(XK.string_to_keysym("Escape"))
        self._thread = threading.Thread(target=self._run, name="freedive-input-monitor", daemon=True)
        self._thread.start()
        return self

    @staticmethod
    def _down(keymap) -> set[int]:
        return {i * 8 + b for i, byte in enumerate(keymap) for b in range(8) if byte >> b & 1}

    def _run(self) -> None:
        root = self.d.screen().root
        keys = self._down(self.d.query_keymap())
        p = root.query_pointer()
        pointer, buttons = (p.root_x, p.root_y), p.mask & 0x1F00
        while not self._stop.wait(self.POLL_S):
            try:
                now_keys = self._down(self.d.query_keymap())
                p = root.query_pointer()
            except Exception as exc:
                self.error = f"input monitor stopped: {exc}"
                self.killswitch.trigger(self.error)
                if self.on_kill:
                    self.on_kill()
                return
            now = time.monotonic()
            ours = now < self.platform.injecting_until
            pressed = now_keys - keys
            if not ours:
                if self.esc in pressed:
                    if self.killswitch.on_escape(now) and self.on_kill:
                        self.on_kill()
                if pressed - {self.esc}:
                    self.on_user_input("key_down", min(pressed - {self.esc}), now)
                if (p.mask & 0x1F00) & ~buttons:
                    self.on_user_input("mouse_down", None, now)
                elif (p.root_x, p.root_y) != pointer:
                    self.on_user_input("mouse_move", None, now)
            keys, pointer, buttons = now_keys, (p.root_x, p.root_y), p.mask & 0x1F00

    def stop(self) -> None:
        self._stop.set()
