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
