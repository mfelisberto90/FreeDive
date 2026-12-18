import asyncio

import pytest

from freedive.engine import Session, SessionError
from freedive.platforms import FakePlatform


def run(coro):
    return asyncio.run(coro)


async def never_asked(message, rememberable):  # a confirm callback that must not be reached
    raise AssertionError(f"unexpected confirmation: {message}")


async def yes(message, rememberable):
    return True, False


async def no(message, rememberable):
    return False, False


async def cannot_ask(message, rememberable):
    return None, False


def make(**kw):
    p = FakePlatform()
    return p, Session(p, **kw)


def drive(s):
    s.set_mode("drive", granted=True)


def test_act_needs_a_screenshot_first():
    _, s = make()
    with pytest.raises(SessionError, match="observe first"):
        run(s.act(["click 10 10"], never_asked))


def test_observe_reports_screenshot_geometry():
    _, s = make()
    meta, jpeg = s.observe()
    assert (meta["width"], meta["height"]) == (1280, 720)
    assert meta["mode"] == "dry-run"
    assert jpeg[:2] == b"\xff\xd8"
    assert meta["cursor_in_screenshot"] == [640, 360]


def test_dry_run_sends_nothing_and_describes_events():
    p, s = make()
    s.observe()
    r = run(s.act(["click 640 360", 'type "hi"', "press control+t"], never_asked))
    assert p.posted == []
    assert r.stopped is None
    assert r.lines[0] == "would: click 640 360 -> mouse_move(801,451); mouse_down(801,451 left); mouse_up(801,451 left)"
    assert r.lines[2] == "would: press control+t -> key_down(control); key_down(t); key_up(t); key_up(control)"
    assert len(r.lines) == 3


def test_drive_maps_screenshot_pixels_to_screen_pixels():
    p, s = make()
    s.observe()
    drive(s)
    r = run(s.act(["click 640 360"], never_asked))
    assert r.executed == 1 and r.stopped is None
    kinds = [e.kind for e in p.posted]
    assert kinds == ["mouse_move", "mouse_down", "mouse_up"]
    assert (round(p.posted[0].x), round(p.posted[0].y)) == (801, 451)  # 1600x900 screen, 1280x720 shot


def test_drive_needs_approval():
    _, s = make()
    with pytest.raises(SessionError, match="not approved"):
        s.set_mode("drive", granted=False)
    _, s2 = make(drive_preapproved=True)
    assert s2.set_mode("drive", granted=False) == {"mode": "drive"}


def test_out_of_frame_coordinates_are_rejected():
    p, s = make()
    s.observe()
    drive(s)
    r = run(s.act(["click 5000 10", "click 1 1"], never_asked))
    assert "outside screenshot" in r.stopped
    assert p.posted == []


def test_safety_gate_denies_dangerous_text():
    p, s = make()
    s.observe()
    drive(s)
    r = run(s.act(['type "sudo rm -rf /"', "click 1 1"], never_asked))
    assert "denied by the safety gate" in r.stopped
    assert p.posted == []


def test_risky_actions_ask_the_person():
    p, s = make()
    s.observe()
    drive(s)
    r = run(s.act(["press control+w"], no))
    assert "declined" in r.stopped and p.posted == []
    r = run(s.act(["press control+w"], cannot_ask))
    assert "cannot show an approval prompt" in r.stopped and p.posted == []
    r = run(s.act(["press control+w"], yes))
    assert r.stopped is None
    assert [e.kind for e in p.posted] == ["key_down", "key_down", "key_up", "key_up"]


def test_dry_run_reports_what_would_ask():
    _, s = make()
    s.observe()
    r = run(s.act(["press control+w"], never_asked))
    assert r.lines[0].startswith("would ask first: press control+w")


def test_escape_twice_stops_and_requires_a_fresh_screenshot():
    p, s = make()
    s.observe()
    drive(s)
    p.user_presses_escape_twice()
    assert s.mode == "dry-run" and s.paused
    with pytest.raises(SessionError, match="Esc pressed twice"):
        run(s.act(["click 1 1"], never_asked))
    s.observe()
    assert s.paused is None and not s.killswitch.stopped
    with pytest.raises(SessionError, match="not approved"):
        s.set_mode("drive", granted=False)  # approval is asked again after a stop


def test_user_input_mid_batch_pauses():
    p, s = make()
    s.observe()
    drive(s)

    original = p._post

    def post_then_user_moves(e):
        original(e)
        if e.kind == "mouse_up":
            p.user_moves_mouse(5, 5)

    p._post = post_then_user_moves
    r = run(s.act(["click 10 10", "click 20 20"], never_asked))
    assert "paused" in r.stopped
    assert r.executed == 1
    assert s.paused


def test_hold_is_released_by_stop():
    p, s = make()
    s.observe()
    drive(s)
    run(s.act(["hold shift", "hold mouse"], never_asked))
    assert s.held.describe() == "shift, mouse:left"
    out = s.stop()
    assert out["mode"] == "dry-run" and len(out["released"]) == 2
    assert [e.kind for e in p.posted[-2:]] == ["mouse_up", "key_up"]


def test_unsupported_and_note_verbs():
    _, s = make()
    s.observe()
    r = run(s.act(['say "looking"', 'done "finished"'], never_asked))
    assert r.lines == ["say: looking", "done: finished"]
    r = run(s.act(["copy 1 1 50 50"], never_asked))
    assert "not supported" in r.stopped


def test_open_goes_through_the_platform():
    p, s = make()
    s.observe()
    r = run(s.act(['open "https://example.com"'], never_asked))
    assert r.lines == ["would open 'https://example.com'"]
    drive(s)
    run(s.act(['open "https://example.com"'], never_asked))
    assert p.opened == ["https://example.com"]


def test_too_many_lines():
    _, s = make()
    s.observe()
    with pytest.raises(SessionError, match="at most"):
        run(s.act(["wait 1"] * 26, never_asked))


def test_typing_with_spaces_asks_and_can_be_remembered_for_the_session():
    p, s = make()
    s.observe()
    drive(s)
    calls = []

    async def approve_and_remember(message, rememberable):
        calls.append(rememberable)
        return True, True

    r = run(s.act(['type "hello world"', 'type "second line of text"'], approve_and_remember))
    assert r.stopped is None and r.executed == 2
    assert calls == [True]  # asked once, then remembered
    # A remembered answer never covers other reasons.
    r = run(s.act(["press control+w"], no))
    assert "declined" in r.stopped
    # Esc twice forgets it.
    p.user_presses_escape_twice()
    s.observe()
    drive(s)
    run(s.act(['type "hello again"'], approve_and_remember))
    assert calls == [True, True]


def test_remember_is_ignored_for_risky_reasons():
    p, s = make()
    s.observe()
    drive(s)
    asked = []

    async def approve_and_remember(message, rememberable):
        asked.append(rememberable)
        return True, True

    run(s.act(["press control+w"], approve_and_remember))
    run(s.act(["press control+w"], approve_and_remember))
    assert asked == [False, False]


def test_focus_guard_brings_the_target_back_before_typing():
    p, s = make()
    p.front = 2  # the browser is in front when Claude looks
    s.observe()
    drive(s)
    original = p._post

    def post_then_chat_app_jumps_in_front(e):
        original(e)
        if e.kind == "unicode":
            p.steal_focus(9, "Claude")

    p._post = post_then_chat_app_jumps_in_front
    r = run(s.act(['type "abc"', 'type "def"'], never_asked))
    assert r.stopped is None, r.text()
    assert p.front == 9  # stolen again after the last line...
    typed = [e.text for e in p.posted if e.kind == "unicode"]
    assert typed == ["abc", "def"]  # ...but every line went to the browser first


def test_focus_guard_stops_when_the_window_cannot_come_back():
    p, s = make()
    p.front = 2
    s.observe()
    drive(s)
    p.steal_focus(9, "Claude")
    p.stubborn = True
    r = run(s.act(['type "secret plan"'], yes))
    assert "'Claude' came to the front" in r.stopped and "'Web browser'" in r.stopped
    assert not any(e.kind == "unicode" for e in p.posted)


def test_a_click_that_changes_window_becomes_the_new_target():
    p, s = make()
    p.front = 1
    p.click_focus = lambda x, y: 2 if y > 600 else None  # e.g. a taskbar button
    s.observe()
    drive(s)
    r = run(s.act(["click 100 700", 'type "skydive"'], never_asked))
    assert r.stopped is None and s.focus == 2 and p.front == 2


def test_answering_a_prompt_is_not_taking_over():
    p, s = make()
    p.front = 2
    s.observe()
    drive(s)

    async def person_clicks_allow_in_chat_window(message, rememberable):
        p.user_moves_mouse(10, 10)  # moving to the prompt...
        p.steal_focus(9, "Claude")  # ...which also takes the focus
        return True, False

    r = run(s.act(['type "a"', "press control+w"], person_clicks_allow_in_chat_window))
    assert r.stopped is None, r.text()
    keys = [e.key for e in p.posted if e.kind == "key_down"]
    assert keys == ["control", "w"] and p.front == 2


def test_observe_in_drive_restores_the_target_window():
    p, s = make()
    p.front = 2
    s.observe()
    drive(s)
    p.steal_focus(9, "Claude")
    meta, _ = s.observe()
    assert p.front == 2 and meta["window_in_front"] == "Web browser"


def test_freedive_pressing_the_talk_key_itself_is_flagged():
    from freedive.voice import FakeHotkey

    p, s = make()
    s.observe()
    drive(s)

    class V:
        hotkey = FakeHotkey("ctrl+space")

    s.voice = V()
    seen = []
    original = p._post

    def record(e):
        seen.append(s.pressing_talk_key)
        original(e)

    p._post = record
    run(s.act(["press control+space"], yes))
    assert seen and all(seen)
    seen.clear()
    run(s.act(["press control+t", "click 5 5"], never_asked))
    assert seen and not any(seen)
