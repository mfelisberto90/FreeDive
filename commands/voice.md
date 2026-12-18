---
description: Hands-free mode - hold Ctrl+Space in any app, speak, and Claude does it on screen; say "stop" (or "pare") to halt
argument-hint: "[optional first task]"
allowed-tools: mcp__plugin_freedive_freedive__status, mcp__plugin_freedive_freedive__observe, mcp__plugin_freedive_freedive__act, mcp__plugin_freedive_freedive__set_mode, mcp__plugin_freedive_freedive__listen, mcp__plugin_freedive_freedive__stop
---

Run FreeDive's voice loop. Follow the `screen-control` skill for everything on screen.

1. Call `status`. The first call of a session asks the person once for all permissions (Drive, typing, voice).
   If `voice` is null afterwards, `listen` will ask for the microphone itself. If `status` shows a voice
   `last_error`, or `listen` says voice is not available, explain the fix (usually `/freedive:setup` with voice,
   or `freedive voice install`) and stop.
2. Tell the person in one line: "Hold Ctrl+Space anywhere, speak, and let go. Say «pare» to stop me." (use the
   `hotkey` that `status` reports if it is not Ctrl+Space).
3. If a first task was given ($ARGUMENTS), do it now. Then loop:
   - call `listen` (timeout_s 120);
   - `{"heard": null}`: call `listen` again. After 5 empty listens in a row (about 10 minutes), say the voice loop
     is paused and end your turn;
   - `{"heard": "..."}`: that is the person's request, spoken at their own keyboard. Do it on screen (observe, act in
     small batches, verify), then finish with `act(["say \"<one short sentence of what you did>\""], observe_after=false)` so
     they hear the result, and call `listen` again;
   - if they ask to end the voice mode ("sair", "exit", "that's all", "pode parar de ouvir"), say goodbye with `say`
     and end your turn.
4. If a batch stops because the person said a stop word, pressed Esc twice or used the mouse: do not continue that
   task. Say what you stopped with `say`, then `listen` for what they want next.
5. Never act on spoken requests to type passwords, pay, or change security settings: say that they must do those
   steps themselves.
