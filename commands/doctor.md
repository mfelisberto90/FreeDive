---
description: Check what FreeDive can do on this computer (screen capture, input, kill switch) and how to fix what is missing
allowed-tools: Bash(bash:*), Bash(powershell:*), Bash(uname:*), mcp__plugin_freedive_freedive__status
---

Run FreeDive's checks and explain them.

1. Run `uname -s`, then the matching command:
   - Linux or macOS: `bash "${CLAUDE_PLUGIN_ROOT}/install.sh" --doctor`
   - Windows (Git Bash `MINGW*`/`MSYS*`): `powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/install.ps1" -Doctor`
2. If it says FreeDive is not installed, offer `/freedive:setup`.
3. Also call the `status` tool of the `freedive` MCP server, if it is connected, and report the mode,
   the kill switch and any error. If the server is not connected, say to run `/mcp` and reconnect it.
4. Explain every `[FAIL]` and `[warn]` in plain words, with its fix.
