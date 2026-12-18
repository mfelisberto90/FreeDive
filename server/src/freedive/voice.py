"""Voice: hold a hotkey anywhere, speak, let go; Claude gets the words.

Built on Freefall's voice pieces:
- `freefall.audio.local_speech`: speech-to-text on this computer (ONNX on the
  CPU, default `whisper:small`, auto-detects the language). The model is fetched
  once, pinned and hash-checked; after that nothing leaves the machine.
- `freefall.audio.utterance`: `heard_speech` (silence is never transcribed),
  `clean_transcript` (drops noise tags) and `is_stop` ("stop", "pare", "para",
  "arrête", ... as a whole utterance stops FreeDive at once).

What FreeDive adds: the push-to-talk hotkey (X11 key grab, Windows
RegisterHotKey), the recorder, a queue the `listen` MCP tool reads, and
optional spoken replies and desktop notifications.

Claude Code has no stable way for a plugin to type into the conversation on
its own (Channels are a research preview, terminal only), so voice works as a
loop Claude runs: `listen` waits for the next utterance, Claude acts on it,
then listens again (`/freedive:voice`).
"""

from __future__ import annotations

import asyncio
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable

RATE = 16_000
MAX_UTTERANCE_S = 45
DEFAULT_KEY = "ctrl+space"
# Freefall v0.3.0 defaults to parakeet:v3, but the revision it pins was removed
# from Hugging Face (404), and so was canary. Whisper models still match their
# pinned hashes. small: 250 MB, fast on a laptop CPU; turbo: 1.1 GB, more accurate.
DEFAULT_MODEL = "whisper:small"


@dataclass
class Utterance:
    text: str
    at: float  # time.monotonic() when it was heard
    ms: float  # transcription time


class VoiceError(RuntimeError):
    pass


# -- hotkey spec ---------------------------------------------------------------
MODIFIERS = {"ctrl": "control", "control": "control", "alt": "alt", "shift": "shift", "super": "super", "win": "super"}


def parse_hotkey(spec: str) -> tuple[frozenset[str], str]:
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if len(parts) < 2:
        raise VoiceError(f"hotkey {spec!r} needs a modifier and a key, like ctrl+space")
    mods, key = parts[:-1], parts[-1]
    unknown = [m for m in mods if m not in MODIFIERS]
    if unknown:
        raise VoiceError(f"unknown modifier {unknown[0]!r} in {spec!r} (use ctrl, alt, shift or super)")
    return frozenset(MODIFIERS[m] for m in mods), key


def pretty(spec: str) -> str:
    mods, key = parse_hotkey(spec)
    order = ["control", "alt", "shift", "super"]
    names = {"control": "Ctrl", "alt": "Alt", "shift": "Shift", "super": "Super"}
    return "+".join([names[m] for m in order if m in mods] + [key.capitalize()])


# -- hotkeys -------------------------------------------------------------------
class Hotkey:
    """Calls on_press when the combination goes down and on_release when the
    key comes up. Implementations swallow the key so the app in front never
    sees it."""

    def __init__(self, spec: str):
        self.spec = spec
        self.mods, self.key = parse_hotkey(spec)

    def start(self, on_press: Callable[[], None], on_release: Callable[[], None]) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        pass


class X11Hotkey(Hotkey):
    def start(self, on_press, on_release) -> None:
        from Xlib import X, XK, display
        from Xlib.error import CatchError

        self.d = d = display.Display()
        root = d.screen().root
        sym = XK.string_to_keysym(self.key) or XK.string_to_keysym(self.key.capitalize())
        if not sym:
            raise VoiceError(f"unknown key {self.key!r}")
        self.code = d.keysym_to_keycode(sym)
        masks = {"control": X.ControlMask, "alt": X.Mod1Mask, "shift": X.ShiftMask, "super": X.Mod4Mask}
        self.mask = 0
        for m in self.mods:
            self.mask |= masks[m]
        # Caps Lock and Num Lock change the modifier state: grab every variant.
        self.variants = [self.mask | extra for extra in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask)]
        err = CatchError()
        for m in self.variants:
            root.grab_key(self.code, m, False, X.GrabModeAsync, X.GrabModeAsync, onerror=err)
        d.sync()
        if err.get_error():
            for m in self.variants:
                root.ungrab_key(self.code, m)
            d.sync()
            raise VoiceError(
                f"{pretty(self.spec)} is already used by another program. Pick another key with "
                "FREEDIVE_VOICE_KEY (for example super+space or alt+space) and restart Claude Code"
            )
        self.root, self.X = root, X
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(on_press, on_release), name="freedive-hotkey", daemon=True)
        self._thread.start()

    def _down(self) -> bool:
        keymap = self.d.query_keymap()
        return bool(keymap[self.code // 8] >> (self.code % 8) & 1)

    def _run(self, on_press, on_release) -> None:
        X, held = self.X, False
        while not self._stop.is_set():
            if not self.d.pending_events():
                time.sleep(0.01)
                continue
            ev = self.d.next_event()
            if ev.type == X.KeyPress and ev.detail == self.code and not held:
                held = True
                on_press()
            elif ev.type == X.KeyRelease and ev.detail == self.code and held:
                time.sleep(0.03)  # key auto-repeat sends release+press pairs while held
                if self._down():
                    continue
                held = False
                on_release()

    def stop(self) -> None:
        if getattr(self, "_stop", None):
            self._stop.set()
            for m in self.variants:
                self.root.ungrab_key(self.code, m)
            self.d.sync()


class WindowsHotkey(Hotkey):  # pragma: no cover - Windows only
    VK = {"space": 0x20, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B}

    def start(self, on_press, on_release) -> None:
        import ctypes
        from ctypes import wintypes

        vk = self.VK.get(self.key) or (ord(self.key.upper()) if len(self.key) == 1 else None)
        if vk is None:
            raise VoiceError(f"unsupported key {self.key!r} on Windows")
        flags = 0x4000  # MOD_NOREPEAT
        for m, bit in (("alt", 1), ("control", 2), ("shift", 4), ("super", 8)):
            if m in self.mods:
                flags |= bit
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32")
        ready, failed = threading.Event(), []

        def loop():
            if not user32.RegisterHotKey(None, 1, flags, vk):
                failed.append(ctypes.get_last_error())
                ready.set()
                return
            self.thread_id = kernel32.GetCurrentThreadId()
            ready.set()
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    on_press()
                    while user32.GetAsyncKeyState(vk) & 0x8000:
                        time.sleep(0.015)
                    on_release()
            user32.UnregisterHotKey(None, 1)

        self._thread = threading.Thread(target=loop, name="freedive-hotkey", daemon=True)
        self._thread.start()
        ready.wait(2)
        if failed:
            raise VoiceError(f"{pretty(self.spec)} is already used by another program; set FREEDIVE_VOICE_KEY")

    def stop(self) -> None:
        import ctypes

        if getattr(self, "thread_id", None):
            ctypes.WinDLL("user32").PostThreadMessageW(self.thread_id, 0x0012, 0, 0)  # WM_QUIT


class FakeHotkey(Hotkey):
    """Tests press and release it by hand."""

    def start(self, on_press, on_release) -> None:
        self.on_press, self.on_release = on_press, on_release


def make_hotkey(spec: str) -> Hotkey:
    if sys.platform == "win32":
        return WindowsHotkey(spec)
    if sys.platform.startswith("linux"):
        return X11Hotkey(spec)
    raise VoiceError("voice in FreeDive needs Linux (X11) or Windows; on macOS use Freefall.app's own voice")


# -- recorder ------------------------------------------------------------------
class Recorder:
    """The default microphone, 16 kHz mono PCM16, while the hotkey is held."""

    def __init__(self) -> None:
        try:
            import sounddevice  # noqa: F401
        except (ImportError, OSError) as exc:
            raise VoiceError(f"the microphone library is missing ({exc}); run the installer with voice") from exc
        self._buf = bytearray()
        self._stream = None

    def start(self) -> None:
        import sounddevice as sd

        self._buf = bytearray()
        limit = MAX_UTTERANCE_S * RATE * 2

        def cb(indata, frames, t, status):
            if len(self._buf) < limit:
                self._buf.extend(bytes(indata))

        self._stream = sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", callback=cb)
        self._stream.start()

    def stop(self) -> bytes:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        return bytes(self._buf)


class FakeRecorder:
    def __init__(self, pcm: bytes = b""):
        self.pcm = pcm

    def start(self) -> None:
        pass

    def stop(self) -> bytes:
        return self.pcm


# -- transcriber ---------------------------------------------------------------
class Transcriber:
    def __init__(self, model: str = DEFAULT_MODEL, language: str = ""):
        from freefall.audio import local_speech

        if model not in local_speech.MODELS:
            raise VoiceError(f"unknown speech model {model!r}; choose one of {', '.join(local_speech.MODELS)}")
        problem = local_speech.problem(model)
        if problem:
            raise VoiceError(f"{problem}. Install it with: freedive voice install {model}")
        self.model = model
        self._stt = local_speech.LocalTranscription(model, language)

    def warm(self) -> None:
        asyncio.run(self._stt.warm())

    def __call__(self, pcm: bytes) -> tuple[str, float]:
        text = asyncio.run(self._stt.transcribe(pcm, RATE))
        return text, self._stt.last_ms


# -- desktop feedback ----------------------------------------------------------
def notify(title: str, body: str = "") -> None:
    if not sys.platform.startswith("linux") or not shutil.which("notify-send"):
        return
    try:
        subprocess.Popen(
            ["notify-send", "-a", "FreeDive", "-t", "2500", "-h", "string:x-canonical-private-synchronous:freedive", title, body],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
    except OSError:
        pass


def speak(text: str, language: str = "") -> bool:
    """Say it aloud with the system voice (spd-say on Linux, SAPI on Windows)."""
    text = text.strip()[:400]
    if not text:
        return False
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if sys.platform.startswith("linux") and shutil.which("spd-say"):
            cmd = ["spd-say", "-w"] + (["-l", language] if language else []) + ["--", text]
            subprocess.Popen(cmd, start_new_session=True, **quiet)
            return True
        if sys.platform == "win32":  # pragma: no cover - Windows only
            script = (
                "Add-Type -AssemblyName System.Speech;"
                "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak([Console]::In.ReadToEnd())"
            )
            p = subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", script],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            p.stdin.write(text.encode("utf-8"))
            p.stdin.close()
            return True
    except OSError:
        return False
    return False


# -- the voice session ---------------------------------------------------------
class Voice:
    """Push-to-talk -> local transcript -> queue (or stop on a stop word)."""

    def __init__(
        self,
        *,
        hotkey: Hotkey | None = None,
        recorder=None,
        transcriber=None,
        on_stop_word: Callable[[str], None] = lambda text: None,
        ignore: Callable[[], bool] = lambda: False,
        feedback: bool = True,
    ):
        from freefall.audio.utterance import clean_transcript, heard_speech, is_stop

        self.key = os.environ.get("FREEDIVE_VOICE_KEY", DEFAULT_KEY)
        self.hotkey = hotkey or make_hotkey(self.key)
        self.recorder = recorder or Recorder()
        self.transcriber = transcriber or Transcriber(
            os.environ.get("FREEDIVE_VOICE_MODEL", DEFAULT_MODEL), os.environ.get("FREEDIVE_VOICE_LANGUAGE", "")
        )
        self.on_stop_word = on_stop_word
        self.ignore = ignore
        self.feedback = feedback
        self._heard_speech, self._clean, self._is_stop = heard_speech, clean_transcript, is_stop
        self.queue: queue.Queue[Utterance] = queue.Queue()
        self.recording = False
        self.last_error: str | None = None
        self._work: queue.Queue[bytes | None] = queue.Queue()
        self._worker = threading.Thread(target=self._transcribe_loop, name="freedive-stt", daemon=True)

    def start(self) -> None:
        self.hotkey.start(self._pressed, self._released)
        self._worker.start()
        if hasattr(self.transcriber, "warm"):
            threading.Thread(target=self.transcriber.warm, name="freedive-stt-warm", daemon=True).start()

    def stop(self) -> None:
        self.hotkey.stop()
        self._work.put(None)

    def _pressed(self) -> None:
        if self.ignore():  # FreeDive itself pressed the combination
            return
        try:
            self.recorder.start()
            self.recording = True
            if self.feedback:
                notify("🎙️ FreeDive is listening", f"release {pretty(self.key)} when you are done")
        except Exception as exc:
            self.last_error = f"microphone: {exc}"
            if self.feedback:
                notify("FreeDive cannot use the microphone", str(exc))

    def _released(self) -> None:
        if not self.recording:
            return
        self.recording = False
        try:
            pcm = self.recorder.stop()
        except Exception as exc:
            self.last_error = f"microphone: {exc}"
            return
        self._work.put(pcm)

    def _transcribe_loop(self) -> None:
        while True:
            pcm = self._work.get()
            if pcm is None:
                return
            if not pcm or not self._heard_speech(pcm, RATE):
                if self.feedback:
                    notify("FreeDive heard nothing", "hold the keys while you speak")
                continue
            try:
                raw, ms = self.transcriber(pcm)
            except Exception as exc:
                self.last_error = f"speech-to-text: {exc}"
                if self.feedback:
                    notify("FreeDive could not transcribe", str(exc))
                continue
            text = self._clean(raw).strip()
            if not text:
                continue
            if self._is_stop(text):
                if self.feedback:
                    notify("⏹️ FreeDive stopped", f"you said “{text}”")
                self.on_stop_word(text)
                continue
            if self.feedback:
                notify("FreeDive heard", text)
            self.queue.put(Utterance(text, time.monotonic(), ms))

    async def listen(self, timeout_s: float) -> Utterance | None:
        try:
            return await asyncio.to_thread(self.queue.get, True, timeout_s)
        except queue.Empty:
            return None

    def status(self) -> dict:
        return {
            "hotkey": pretty(self.key),
            "model": getattr(self.transcriber, "model", "custom"),
            "recording": self.recording,
            "waiting": self.queue.qsize(),
            "last_error": self.last_error,
        }
