"""Pick the platform backend for this computer."""

from __future__ import annotations

import os
import sys

from .base import FakePlatform, Monitor, Platform, PlatformError

__all__ = ["FakePlatform", "Monitor", "Platform", "PlatformError", "make_platform"]


def make_platform() -> Platform:
    """The real backend, or the fake one when FREEDIVE_FAKE=1 (no screen is
    read and no input is sent: for demos and tests)."""
    if os.environ.get("FREEDIVE_FAKE") == "1":
        return FakePlatform()
    if sys.platform == "win32":
        from .windows import WindowsPlatform

        return WindowsPlatform()
    if sys.platform.startswith("linux"):
        from .x11 import X11Platform

        return X11Platform()
    if sys.platform == "darwin":
        raise PlatformError(
            "on macOS FreeDive uses the original Freefall app and its MCP server: run the installer "
            "for macOS (it sets that up), or set FREEDIVE_FAKE=1 to try the engine with a fake screen"
        )
    raise PlatformError(f"{sys.platform} is not supported")
