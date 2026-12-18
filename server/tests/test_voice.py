import array
import asyncio
import math
import time

import pytest

from freedive.voice import FakeHotkey, FakeRecorder, Voice, VoiceError, parse_hotkey, pretty


def tone(seconds=0.5, rate=16000):
    return array.array("h", (int(8000 * math.sin(i / 8)) for i in range(int(seconds * rate)))).tobytes()


def make(heard, pcm=None, **kw):
    stops = []
    v = Voice(
        hotkey=FakeHotkey("ctrl+space"),
        recorder=FakeRecorder(tone() if pcm is None else pcm),
        transcriber=lambda audio: (heard.pop(0), 5.0),
        on_stop_word=stops.append,
        feedback=False,
        **kw,
    )
    v.start()
    return v, stops


def talk(v):
    v.hotkey.on_press()
    v.hotkey.on_release()


def wait_for(cond, s=2.0):
    end = time.time() + s
    while time.time() < end and not cond():
        time.sleep(0.01)
    return cond()


def test_hotkey_specs():
    assert parse_hotkey("Ctrl+Space") == (frozenset({"control"}), "space")
    assert pretty("super+alt+f9") == "Alt+Super+F9"
    with pytest.raises(VoiceError):
        parse_hotkey("space")
    with pytest.raises(VoiceError):
        parse_hotkey("hyper+space")


def test_speech_is_queued_and_listen_returns_it():
    v, _ = make(["open Firefox"])
    talk(v)
    heard = asyncio.run(v.listen(2))
    assert heard.text == "open Firefox" and heard.ms == 5.0


def test_silence_is_never_transcribed():
    v, _ = make(["should not be used"], pcm=b"\x00\x00" * 16000)
    talk(v)
    assert asyncio.run(v.listen(0.3)) is None


def test_noise_tags_are_dropped():
    v, _ = make(["[BLANK_AUDIO]", "(coughing) abra o terminal"])
    talk(v)
    talk(v)
    assert asyncio.run(v.listen(2)).text == "abra o terminal"


def test_stop_words_stop_instead_of_queueing():
    v, stops = make(["pare", "stop the timer"])
    talk(v)
    assert wait_for(lambda: stops == ["pare"])
    talk(v)
    assert asyncio.run(v.listen(2)).text == "stop the timer"  # a task, not a stop word


def test_freedive_pressing_the_hotkey_itself_is_ignored():
    v, _ = make(["x"], ignore=lambda: True)
    talk(v)
    assert asyncio.run(v.listen(0.3)) is None


def test_listen_times_out():
    v, _ = make([])
    t = time.time()
    assert asyncio.run(v.listen(0.2)) is None
    assert time.time() - t < 1.5
