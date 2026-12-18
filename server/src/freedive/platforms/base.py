"""What the engine needs from an operating system, plus a fake for tests.

Every platform speaks Freefall's types: `DisplayGeometry` for where a display
sits in global screen space, and `OSEvent` for one input event. Coordinates
are physical pixels on Linux (X11) and Windows (per-monitor DPI aware).
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from freefall.act.events import OSEvent
from freefall.safety.killswitch import KillSwitch
from freefall.types import DisplayGeometry
from PIL import Image, ImageDraw

# (kind, keycode, at): kind is key_down | mouse_down | mouse_move | scroll.
UserInputCallback = Callable[[str, "int | None", float], None]


class PlatformError(RuntimeError):
    """The platform cannot be used, with a plain-words reason and fix."""


class Monitor:
    """A running listen-only input monitor. `killswitch` may be swapped for a
    fresh one after a stop; the monitor always reads the current attribute."""

    def __init__(self, killswitch: KillSwitch):
        self.killswitch = killswitch
        self.error: str | None = None

    def stop(self) -> None:  # pragma: no cover - trivial
        pass


class Platform:
    """Base class. Subclasses implement every method."""

    name = "base"
    # The platform name Freefall's safety gate uses for its key-combo rules.
    gate_platform = "linux"
    # Longest `type` text the backend takes in one command.
    max_type_chars = 1_000

    def __init__(self) -> None:
        self._post_lock = threading.Lock()
        # Until this monotonic time, input the monitor sees is our own.
        self.injecting_until = 0.0

    # -- screen -------------------------------------------------------------
    def displays(self) -> list[DisplayGeometry]:
        raise NotImplementedError

    def grab(self, display: DisplayGeometry, max_edge: int) -> Image.Image:
        raise NotImplementedError

    def cursor(self) -> tuple[float, float]:
        raise NotImplementedError

    # -- input --------------------------------------------------------------
    def _post(self, e: OSEvent) -> None:
        raise NotImplementedError

    def post(self, e: OSEvent) -> None:
        """Post one event. Serialized, and marked as ours for the monitor."""
        with self._post_lock:
            self.injecting_until = time.monotonic() + 10.0
            try:
                self._post(e)
            finally:
                self.injecting_until = time.monotonic() + 0.15

    def start_monitor(
        self, killswitch: KillSwitch, on_user_input: UserInputCallback, on_kill: Callable[[], None]
    ) -> Monitor:
        raise NotImplementedError

    def open(self, target: str, live: bool) -> str:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"backend": self.name}


class FakePlatform(Platform):
    """No real screen, no real input: one 1600x900 display with a test image,
    and every posted event recorded in `posted`. Used by tests and by
    `FREEDIVE_FAKE=1` demos."""

    name = "fake"

    def __init__(self, width: int = 1600, height: int = 900) -> None:
        super().__init__()
        self.width, self.height = width, height
        self.posted: list[OSEvent] = []
        self.opened: list[str] = []
        self.pointer = (width / 2, height / 2)
        self.monitor: Monitor | None = None
        self._on_user_input: UserInputCallback | None = None
        self._on_kill: Callable[[], None] | None = None

    def displays(self) -> list[DisplayGeometry]:
        return [DisplayGeometry(1, 0.0, 0.0, float(self.width), float(self.height), 1.0, True)]

    def grab(self, display: DisplayGeometry, max_edge: int) -> Image.Image:
        from freefall.capture.gate import downscale

        img = Image.new("RGB", (int(display.width_pt), int(display.height_pt)), (24, 64, 112))
        draw = ImageDraw.Draw(img)
        draw.rectangle((100, 100, 500, 220), fill=(240, 240, 240))
        draw.text((120, 140), "FreeDive test screen", fill=(0, 0, 0))
        return downscale(img, max_edge)

    def cursor(self) -> tuple[float, float]:
        return self.pointer

    def _post(self, e: OSEvent) -> None:
        self.posted.append(e)
        if e.x is not None and e.y is not None and e.kind in {"mouse_move", "mouse_drag", "mouse_down", "mouse_up"}:
            self.pointer = (e.x, e.y)

    def start_monitor(self, killswitch, on_user_input, on_kill) -> Monitor:
        self.monitor = Monitor(killswitch)
        self._on_user_input, self._on_kill = on_user_input, on_kill
        return self.monitor

    # Test helpers: what a person at the keyboard would do.
    def user_moves_mouse(self, x: float, y: float) -> None:
        self.pointer = (x, y)
        if self._on_user_input:
            self._on_user_input("mouse_move", None, time.monotonic())

    def user_presses_escape_twice(self) -> None:
        now = time.monotonic()
        ks = self.monitor.killswitch if self.monitor else None
        if ks is not None:
            ks.on_escape(now)
            if ks.on_escape(now + 0.2) and self._on_kill:
                self._on_kill()

    def open(self, target: str, live: bool) -> str:
        if live:
            self.opened.append(target)
            return f"opened {target!r}"
        return f"would open {target!r}"
