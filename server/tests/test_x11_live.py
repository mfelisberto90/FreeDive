"""The real X11 backend, against a virtual X server (Xvfb) in CI.

Skipped unless FREEDIVE_X11_LIVE=1: on a developer's desktop these tests
would move the real pointer. CI runs them under `xvfb-run`.
"""

import asyncio
import os
import shutil
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("FREEDIVE_X11_LIVE") != "1" or not sys.platform.startswith("linux"),
    reason="needs FREEDIVE_X11_LIVE=1 and an X server you do not mind being driven (Xvfb)",
)


@pytest.fixture()
def platform():
    os.environ.setdefault("XDG_SESSION_TYPE", "x11")
    from freedive.platforms.x11 import X11Platform

    return X11Platform()


def test_displays_capture_and_pointer(platform):
    displays = platform.displays()
    assert displays and displays[0].width_pt == 1600
    img = platform.grab(displays[0], 1280)
    assert img.size == (1280, 720)
    x, y = platform.cursor()
    assert 0 <= x < 1600 and 0 <= y < 900


def test_drive_moves_clicks_scrolls_types(platform):
    from freedive.engine import Session

    async def no_prompt(message, rememberable):
        # Typing text with spaces asks (focus unknown); nothing else here may.
        assert rememberable, message
        return True, True

    s = Session(platform)
    s.observe()
    s.set_mode("drive", granted=True)
    result = asyncio.run(
        s.act(
            [
                "move 640 360",
                "click 100 100",
                "scroll 640 360 0 120",
                "drag 10 10 200 200",
                'type "Hello, ç € ü"',
                "press control+a",
                "hold shift",
                "release shift",
            ],
            no_prompt,
        )
    )
    assert result.stopped is None, result.text()
    assert result.executed == 8
    x, y = platform.cursor()
    assert (round(x), round(y)) == (251, 251)  # pixel centre of 200,200 in a 1280-wide shot of 1600 px
    assert s.held.describe() == "none"


def test_monitor_sees_user_input_and_escape_twice(platform):
    if not shutil.which("xdotool"):
        pytest.skip("xdotool simulates the person in this test")
    from freefall.safety.killswitch import KillSwitch

    seen, killed = [], []
    ks = KillSwitch()
    monitor = platform.start_monitor(ks, lambda kind, code, at: seen.append(kind), lambda: killed.append(True))
    assert monitor.error is None
    time.sleep(0.2)
    subprocess.run(["xdotool", "mousemove", "300", "300"], check=True)
    time.sleep(0.2)
    assert "mouse_move" in seen
    for _ in range(2):  # a person holds a key for tens of milliseconds
        subprocess.run(["xdotool", "keydown", "Escape"], check=True)
        time.sleep(0.08)
        subprocess.run(["xdotool", "keyup", "Escape"], check=True)
        time.sleep(0.15)
    time.sleep(0.2)
    assert ks.stopped and killed
    monitor.stop()


def test_typed_text_and_clicks_reach_a_real_window(platform):
    """A Tk window on the virtual display: FreeDive clicks into its entry and types into it."""
    tkinter = pytest.importorskip("tkinter")
    from freedive.engine import Session

    root = tkinter.Tk()
    root.geometry("600x200+0+0")
    entry = tkinter.Entry(root, font=("Helvetica", 18))
    entry.place(x=20, y=40, width=560, height=50)
    clicked = []
    button = tkinter.Button(root, text="Press me", command=lambda: clicked.append(True))
    button.place(x=20, y=120, width=200, height=50)
    for _ in range(20):
        root.update()
        time.sleep(0.02)

    async def approve(message, rememberable):
        assert rememberable, message
        return True, True

    async def run_and_pump(lines):
        s.observe()
        task = asyncio.ensure_future(s.act(lines, approve))
        while not task.done():
            root.update()
            await asyncio.sleep(0.01)
        return task.result()

    s = Session(platform)
    s.set_mode("drive", granted=True)
    shot_scale = 1280 / 1600  # screenshot pixels per screen pixel
    ex, ey = int(300 * shot_scale), int(65 * shot_scale)
    bx, by = int(120 * shot_scale), int(145 * shot_scale)
    result = asyncio.run(run_and_pump([f"click {ex} {ey}", 'type "Olá, ação ç € ü!"', f"click {bx} {by}"]))
    for _ in range(20):
        root.update()
        time.sleep(0.02)
    text = entry.get()
    root.destroy()
    assert result.stopped is None, result.text()
    assert text == "Olá, ação ç € ü!"
    assert clicked == [True]
