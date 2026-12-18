"""`freedive mcp | doctor | voice ... | version`."""

from __future__ import annotations

import argparse
import sys

from . import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freedive", description="FreeDive: screen, input and voice for Claude Code")
    parser.add_argument("--version", action="version", version=f"freedive {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("mcp", help="serve MCP over stdio (Claude Code starts this)")
    doctor = sub.add_parser("doctor", help="check that FreeDive can see the screen, send input and listen here")
    doctor.add_argument("--json", action="store_true", help="print the checks as JSON")
    voice = sub.add_parser("voice", help="voice: install the speech model, or try it")
    vsub = voice.add_subparsers(dest="voice_command")
    inst = vsub.add_parser("install", help="download the on-device speech model (once, hash-checked)")
    inst.add_argument("model", nargs="?", default=None, help="whisper:small (default, 250 MB), whisper:turbo (1.1 GB, more accurate)")
    test = vsub.add_parser("test", help="hold the talk key, speak, and see the transcript (or --wav FILE)")
    test.add_argument("--wav", help="transcribe a 16-bit WAV file instead of the microphone")
    test.add_argument("--seconds", type=int, default=30, help="how long to wait for you (default 30)")
    vsub.add_parser("models", help="list the speech models and which are installed")
    sub.add_parser("version", help="print the version")
    args = parser.parse_args(argv)
    if args.command == "mcp":
        from .server import run

        run()
        return 0
    if args.command == "doctor":
        from .doctor import run as doctor_run

        return doctor_run(as_json=args.json)
    if args.command == "voice":
        return voice_command(args, voice)
    if args.command == "version":
        print(__version__)
        return 0
    parser.print_help()
    return 0


def voice_command(args, parser) -> int:
    import os

    from .voice import DEFAULT_MODEL

    try:
        from freefall.audio import local_speech
    except ImportError:
        print("Voice is not installed. Run the FreeDive installer with --voice (Windows: -Voice).")
        return 1
    if args.voice_command == "models":
        for spec, m in local_speech.MODELS.items():
            size = sum(s for _, s, _ in m.files.values()) / 1e6
            mark = "installed" if local_speech.installed(spec) else "-"
            langs = ", ".join(m.languages) if m.languages else "detects the language"
            print(f"{spec:18} {size:6.0f} MB  {mark:9}  {langs}")
        return 0
    if args.voice_command == "install":
        spec = args.model or os.environ.get("FREEDIVE_VOICE_MODEL", DEFAULT_MODEL)
        if spec not in local_speech.MODELS:
            print(f"unknown model {spec!r}; choose one of: {', '.join(local_speech.MODELS)}")
            return 2
        if not local_speech.runtime_available():
            print("The speech runtime (onnx-asr) is missing. Run the FreeDive installer with --voice.")
            return 1
        if local_speech.installed(spec):
            print(f"{spec} is already installed at {local_speech.model_dir(spec)}")
            return 0
        size = sum(s for _, s, _ in local_speech.MODELS[spec].files.values()) / 1e6
        print(f"Downloading {spec} ({size:.0f} MB, checked against pinned SHA-256 hashes)...")
        last = [-1]

        def progress(f: float) -> None:
            pct = int(f * 100)
            if pct // 5 != last[0]:
                last[0] = pct // 5
                print(f"  {pct:3d}%", flush=True)

        try:
            local_speech.install(spec, progress)
        except Exception as exc:
            print(f"Download failed: {exc}")
            return 1
        print(f"Installed {spec} at {local_speech.model_dir(spec)}. Nothing leaves this computer to transcribe.")
        return 0
    if args.voice_command == "test":
        return voice_test(args)
    parser.print_help()
    return 0


def voice_test(args) -> int:
    import asyncio

    from .voice import RATE, Transcriber, Voice, VoiceError, pretty

    if args.wav:
        from freefall.audio import read_wav

        pcm, rate = read_wav(args.wav)
        try:
            t = Transcriber()
        except VoiceError as exc:
            print(exc)
            return 1
        text = asyncio.run(t._stt.transcribe(pcm, rate))
        print(f"heard: {text!r} ({t._stt.last_ms:.0f} ms)")
        return 0
    try:
        v = Voice(on_stop_word=lambda text: print(f"stop word: {text!r}"))
        v.start()
    except VoiceError as exc:
        print(exc)
        return 1
    print(f"Hold {pretty(v.key)}, say something, and let go. Waiting {args.seconds} s...")
    heard = asyncio.run(v.listen(args.seconds))
    v.stop()
    if heard is None:
        print("Nothing heard." + (f" ({v.last_error})" if v.last_error else ""))
        return 1
    print(f"heard: {heard.text!r} ({heard.ms:.0f} ms, {RATE // 1000} kHz)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
