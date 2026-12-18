"""`freedive doctor`: what works here, and what to fix, in plain words.

Read-only: it takes one screenshot in memory (never saved, never sent) and
sends no input.
"""

from __future__ import annotations

import json
import os
import platform as py_platform
import sys
import time
from importlib import metadata

from . import __version__

OK, WARN, FAIL = "ok", "warn", "fail"
MARK = {OK: "[ok]  ", WARN: "[warn]", FAIL: "[FAIL]"}


def checks() -> list[dict]:
    out: list[dict] = []

    def add(status: str, name: str, detail: str, fix: str = "") -> None:
        out.append({"status": status, "check": name, "detail": detail, "fix": fix})

    add(OK, "FreeDive", __version__)
    v = sys.version_info
    add(OK if v >= (3, 11) else FAIL, "Python", sys.version.split()[0], "" if v >= (3, 11) else "install Python 3.11 or newer")
    try:
        add(OK, "Freefall", metadata.version("freefall"))
    except metadata.PackageNotFoundError:
        add(FAIL, "Freefall", "not installed", "run the FreeDive installer again")
        return out
    add(OK, "System", f"{py_platform.system()} {py_platform.release()} ({py_platform.machine()})")

    fake = os.environ.get("FREEDIVE_FAKE") == "1"
    if fake:
        add(WARN, "Fake mode", "FREEDIVE_FAKE=1: a test screen, and input is recorded instead of sent")
    if sys.platform == "darwin" and not fake:
        add(
            WARN,
            "Engine",
            "macOS uses the original Freefall app and its MCP server (freefall mcp)",
            "install Freefall.app from github.com/walidboulanouar/freefall and keep it open",
        )
        return out
    if sys.platform.startswith("linux") and not fake:
        from .platforms.x11 import session_problem

        problem = session_problem()
        kind = os.environ.get("XDG_SESSION_TYPE") or "unknown"
        add(FAIL if problem else OK, "Session", f"{kind}, DISPLAY={os.environ.get('DISPLAY', '')}", problem or "")
        if problem:
            return out

    from .platforms import PlatformError, make_platform

    try:
        plat = make_platform()
    except PlatformError as exc:
        add(FAIL, "Backend", str(exc))
        return out
    add(OK, "Backend", plat.name)
    try:
        displays = plat.displays()
        add(
            OK if displays else FAIL,
            "Displays",
            ", ".join(f"{d.display_id}: {int(d.width_pt)}x{int(d.height_pt)}{' (primary)' if d.is_main else ''}" for d in displays)
            or "none",
        )
        t = time.perf_counter()
        img = plat.grab(displays[0], 1280)
        ms = (time.perf_counter() - t) * 1000
        blank = img.getextrema() in (((0, 0), (0, 0), (0, 0)),)
        add(
            WARN if blank else OK,
            "Screenshot",
            f"{img.width}x{img.height} in {ms:.0f} ms (kept in memory only)",
            "the screenshot is all black: a screen-capture permission or compositor may block it" if blank else "",
        )
    except Exception as exc:
        add(FAIL, "Screenshot", str(exc))
    try:
        x, y = plat.cursor()
        add(OK, "Pointer", f"at {int(x)},{int(y)}")
    except Exception as exc:
        add(FAIL, "Pointer", str(exc))
    from freefall.safety.killswitch import KillSwitch

    monitor = plat.start_monitor(KillSwitch(), lambda *a: None, lambda: None)
    time.sleep(0.1)
    add(
        FAIL if monitor.error else OK,
        "Kill switch",
        monitor.error or "Esc twice within 1 s stops FreeDive",
        "Drive mode stays off until this works" if monitor.error else "",
    )
    monitor.stop()
    voice_checks(add)
    add(
        OK,
        "Drive approval",
        "pre-approved (FREEDIVE_ALLOW_DRIVE=1)" if os.environ.get("FREEDIVE_ALLOW_DRIVE") == "1" else "asked in Claude Code each session",
    )
    return out


def voice_checks(add) -> None:
    """Voice is optional: problems are warnings, never failures."""
    try:
        from freefall.audio import local_speech
    except ImportError:
        add(WARN, "Voice", "not installed (optional)", "re-run the installer with --voice (Windows: -Voice)")
        return
    try:
        import sounddevice as sd

        device = sd.query_devices(kind="input")
        add(OK, "Microphone", str(device.get("name", "default input")))
    except Exception as exc:
        add(WARN, "Microphone", f"not available: {exc}", "plug in or enable a microphone")
    from .voice import DEFAULT_MODEL, VoiceError, make_hotkey, pretty

    spec = os.environ.get("FREEDIVE_VOICE_MODEL", DEFAULT_MODEL)
    problem = local_speech.problem(spec) if spec in local_speech.MODELS else f"unknown model {spec}"
    add(
        WARN if problem else OK,
        "Speech model",
        problem or f"{spec} (on this computer, nothing is sent)",
        f"freedive voice install {spec}" if problem else "",
    )
    key = os.environ.get("FREEDIVE_VOICE_KEY", "ctrl+space")
    try:
        hk = make_hotkey(key)
        hk.start(lambda: None, lambda: None)
        hk.stop()
        add(OK, "Talk key", f"{pretty(key)} is free")
    except VoiceError as exc:
        add(WARN, "Talk key", str(exc))
    except Exception as exc:
        add(WARN, "Talk key", f"could not check: {exc}")


def run(as_json: bool = False) -> int:
    results = checks()
    if as_json:
        print(json.dumps(results, indent=2))
    else:
        print("FreeDive doctor\n")
        for r in results:
            print(f"{MARK[r['status']]} {r['check']}: {r['detail']}")
            if r["fix"]:
                print(f"       fix: {r['fix']}")
        failed = [r for r in results if r["status"] == FAIL]
        print("\nAll good: FreeDive is ready." if not failed else f"\n{len(failed)} problem(s) to fix.")
    return 1 if any(r["status"] == FAIL for r in results) else 0
