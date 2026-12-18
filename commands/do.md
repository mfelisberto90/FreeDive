---
description: Do a task on the screen with the mouse and keyboard (dry-run first, then Drive with your approval)
argument-hint: "<what to do, e.g. open the Downloads folder>"
allowed-tools: mcp__plugin_freedive_freedive__status, mcp__plugin_freedive_freedive__observe, mcp__plugin_freedive_freedive__act, mcp__plugin_freedive_freedive__set_mode, mcp__plugin_freedive_freedive__stop
---

Do this task on the person's computer: $ARGUMENTS

Follow the `screen-control` skill of this plugin. In short:

1. `status` (the first call of a session asks the person once for all permissions: Drive, typing, voice), then
   `observe` to see the screen.
2. Plan the first few steps as Freefall command lines and run them with `act` in **dry-run** (the default).
   Show the person the plan in one or two lines.
3. Switch to Drive with `set_mode` `drive`. If the person already allowed it in the up-front question it switches
   at once; otherwise they approve it in a prompt (you never approve it).
4. Loop: look at the screenshot `act` returns, then send the next small batch. Re-observe whenever unsure.
5. Stop and hand back to the person for passwords, payment details, verification codes, CAPTCHAs, or anything
   the safety gate declines. Finish with `done "..."` and a one-line summary of what changed.
