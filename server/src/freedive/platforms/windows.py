"""Windows: Freefall's own Python pieces, end to end.

Freefall already ships everything Windows needs in its Python package:
per-monitor DPI awareness, monitor enumeration, mss capture, SendInput
injection (events tagged so its hooks can tell them apart) and the
WH_KEYBOARD_LL / WH_MOUSE_LL listen-only hooks behind Esc twice. FreeDive only
wires them together and adds the session in which Claude may drive.
"""

from __future__ import annotations

from freefall.act.events import OSEvent
from freefall.capture.backends import MSSBackend
from freefall.types import DisplayGeometry

from .. import opener
from .base import Monitor, Platform, PlatformError


class WindowsPlatform(Platform):
    name = "windows-sendinput"
    gate_platform = "windows"

    def __init__(self) -> None:
        super().__init__()
        try:
            from freefall._win32 import ensure_dpi_aware
            from freefall.act.windows import WindowsBackend
            from freefall.capture import displays_win
        except Exception as exc:  # pragma: no cover - Windows only
            raise PlatformError(f"Freefall's Windows modules failed to load: {exc}") from exc
        ensure_dpi_aware()
        self._input = WindowsBackend()
        self.max_type_chars = getattr(WindowsBackend, "max_type_chars", 1_000)
        self._displays = displays_win
        self._capture = MSSBackend()

    def displays(self) -> list[DisplayGeometry]:
        return self._displays.list_displays()

    def grab(self, display: DisplayGeometry, max_edge: int):
        return self._capture.grab(display, max_edge)

    def cursor(self) -> tuple[float, float]:
        return self._displays.cursor_position()

    def _post(self, e: OSEvent) -> None:
        self._input.post(e)

    def start_monitor(self, killswitch, on_user_input, on_kill) -> Monitor:
        from freefall.act.interrupt import UserInputMonitor

        # Freefall's monitor ignores events tagged as injected (OUR_TAG), so
        # unlike X11 it needs no injection window.
        inner = UserInputMonitor(killswitch, on_user_input=on_user_input, on_kill=on_kill).start()
        return _WindowsMonitor(inner)

    def open(self, target: str, live: bool) -> str:
        resolved = opener.resolve(target, _apps)
        if not live:
            return f"would open {resolved.label}"
        opener.launch(resolved)
        return f"opened {resolved.label}"

    # -- windows (focus guard) ---------------------------------------------
    def _user32(self):
        import ctypes

        return ctypes.WinDLL("user32", use_last_error=True)

    def active_window(self) -> int | None:
        hwnd = self._user32().GetForegroundWindow()
        return int(hwnd) or None

    def window_title(self, window: int) -> str:
        import ctypes

        user32 = self._user32()
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(ctypes.c_void_p(window), buf, 512)
        return buf.value

    def activate(self, window: int) -> bool:
        import ctypes

        user32 = self._user32()
        hwnd = ctypes.c_void_p(window)
        if not user32.IsWindow(hwnd):
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        if user32.SetForegroundWindow(hwnd):
            return True
        # Windows lets a process take the foreground right after it sent
        # input: tap Alt (tagged as ours, so the hooks ignore it) and retry.
        self.post(OSEvent("key_down", key="option"))
        self.post(OSEvent("key_up", key="option"))
        return bool(user32.SetForegroundWindow(hwnd))

    def describe(self) -> dict:
        return {"backend": self.name, "session": "windows"}


_apps = opener.AppIndex()


class _WindowsMonitor(Monitor):
    def __init__(self, inner):
        super().__init__(inner.killswitch)
        self.inner = inner
        self.error = inner.error

    @property
    def killswitch(self):
        return self.inner.killswitch

    @killswitch.setter
    def killswitch(self, value):
        # Monitor.__init__ assigns before `inner` exists.
        if "inner" in self.__dict__:
            self.inner.killswitch = value

    def stop(self) -> None:
        self.inner.stop()
