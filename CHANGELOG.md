# Changelog

## 0.2.1 — 2026-12-18

- Docs: README "Test status (beta)" section with what was tested on a real Linux desktop and in CI, what is not
  tested yet and known limits; a "works with your Claude Code plan" callout; how to use Claude's own voice call
  with FreeDive.

- The up-front permissions are now **one yes/no question** ("allow all three for this session?"). Claude Code's
  desktop app cancelled the three-checkbox form before it was shown. Declining falls back to asking each
  permission when needed; a cancelled or unseen question is asked again on the next call (twice at most).

## 0.2.0 — 2026-12-18

- **Voice.** Hold Ctrl+Space in any app, speak, let go: speech is transcribed on the computer with Freefall's
  on-device speech-to-text (default `whisper:small`), and the new `listen` tool hands it to Claude.
  `/freedive:voice` runs a hands-free loop (listen, act, answer out loud, listen). Stop words said on their own
  ("pare", "para", "stop", ...) halt the running batch. `say`/`done` lines are spoken when voice is on.
  Push-to-talk uses an X11 key grab on Linux and RegisterHotKey on Windows.
- **Permissions up front.** The first FreeDive call of a session shows one form: Drive, typing without asking,
  voice. Nothing else interrupts afterwards, except risky steps the safety gate flags.
- `/freedive:do` and `/freedive:voice` pre-approve FreeDive's tools in Claude Code.
- `freedive voice install | test | models`; doctor checks the microphone, the speech model and the talk key;
  installers take `--voice` / `-Voice`.
- Freefall's default `parakeet:v3` (and `canary`) model revisions were removed from Hugging Face, so their
  hash-checked download fails; FreeDive uses `whisper:small`, which still matches.

## 0.1.1 — 2026-12-18

- **Focus guard.** FreeDive remembers the window its actions go to and, before every click or key, brings it back
  if another window jumped in front (a chat app that updates, a notification, the approval prompt). If it cannot,
  the batch stops instead of typing into the wrong window. Found in the first real run: the Claude app came to the
  front mid-task and a typed word landed in its message box.
- Answering an approval prompt no longer counts as "the person took over" and pauses the batch.
- `observe` reports `window_in_front`.
- Live X11 tests run with a window manager (openbox) in CI and cover the focus guard.

## 0.1.0 — 2026-12-18

First release.

- Claude Code plugin `freedive` with the `screen-control` skill and the commands `/freedive:look`, `/freedive:do`,
  `/freedive:stop`, `/freedive:setup` and `/freedive:doctor`.
- MCP server `freedive` with `status`, `observe`, `act`, `set_mode` and `stop`, built on Freefall v0.3.0's
  parser, safety gate, kill switch and event planner.
- Linux X11 backend: mss capture, XTest input, keyboard-layout aware typing, Esc-twice and takeover monitor.
- Windows backend from Freefall's own Windows code (DPI awareness, SendInput, low-level hooks).
- macOS: hands over to the original Freefall (`freefall mcp` with Freefall.app).
- Drive approval and confirmations as MCP elicitation prompts; dry-run by default.
- Installers: `install.sh` (Linux, macOS) and `install.ps1` / `install.cmd` (Windows), plus `freedive doctor`.
