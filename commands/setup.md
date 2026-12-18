---
description: Install or update FreeDive's engine on this computer, then check that it can see the screen
allowed-tools: Bash(bash:*), Bash(powershell:*), Bash(uname:*)
---

Install FreeDive's engine for this computer and report the result.

1. Find the operating system: run `uname -s` (Git Bash on Windows prints `MINGW64_NT-...` or `MSYS_NT-...`).
2. Ask the person whether they want **voice** too (hold Ctrl+Space anywhere and speak; speech-to-text runs on
   this computer; about 250 MB to download). Then run the matching installer, in the foreground, and show its
   output to the person:
   - Linux or macOS (`Linux`, `Darwin`):
     `bash "${CLAUDE_PLUGIN_ROOT}/install.sh" --no-plugin --voice` (or `--no-voice`)
   - Windows (`MINGW*`, `MSYS*`, `CYGWIN*`):
     `powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/install.ps1" -NoPlugin -Voice` (or `-NoVoice`)
   It needs network access (it downloads the pinned Freefall release and its Python packages) and may take a
   minute or two. It never uses sudo or administrator rights.
3. Read the `FreeDive doctor` section at the end. Summarize each `[FAIL]` or `[warn]` line in plain words,
   with its fix. If Python 3.11+ is missing, say how to install it for their system; do not install system
   packages yourself.
4. Tell the person the last step: restart Claude Code, or run `/mcp` and reconnect the `freedive` server
   (on Windows a full restart is needed, so Claude Code sees the new `FREEDIVE_PYTHON` variable).
   Then they can try `/freedive:look`, or `/freedive:voice` for hands-free use.
