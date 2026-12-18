---
description: Take a screenshot and describe what is on the screen, or answer a question about it
argument-hint: "[question about the screen]"
allowed-tools: mcp__plugin_freedive_freedive__observe, mcp__plugin_freedive_freedive__status, mcp__plugin_freedive_freedive__freefall_observe
---

Look at the person's screen and answer: $ARGUMENTS

Call the `observe` tool of the `freedive` MCP server once (on macOS the tool is `freefall_observe`).
If no question was given, describe briefly what is on the screen: the main window, what it shows and
anything that looks like it needs attention. Do not act on anything. Never read out passwords, codes or other
secrets you might see; say that one is visible instead.
