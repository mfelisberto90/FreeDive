# Changelog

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
