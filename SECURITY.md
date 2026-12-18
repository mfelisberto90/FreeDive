# Security

FreeDive lets an AI model move your mouse and type on your keyboard. Its design assumes the model can be
wrong, or can be misled by what is on the screen (a web page that says "type this command"), and keeps the
person at the computer in charge.

## Guarantees

- **Dry-run first.** Each MCP server process starts in dry-run. Real input needs Drive.
- **Drive is approved by the person**, through an MCP elicitation prompt that Claude Code shows. The model's
  own tool call is never the approval. If the client cannot show prompts, Drive is refused, unless the person
  set `FREEDIVE_ALLOW_DRIVE=1` in their own environment.
- **Every line passes Freefall's safety gate** before it runs (offline rules, no model call). Denied lines stop
  the batch; lines the gate wants confirmed ask the person, every time, with no way to pre-approve them.
- **Esc twice** within one second stops everything, releases held keys and buttons, and revokes Drive. Drive
  refuses to start while the kill switch is unavailable.
- **The person's input wins**: mouse or keyboard activity during a batch pauses it.
- **`open` is narrow**: http(s)/mailto links checked by Freefall's rules, existing folders, and apps from the
  desktop's own menu. Never files, never programs from PATH.
- **Local only**: stdio to Claude Code, no network listener, no telemetry, screenshots kept in memory only.

## Limits to know

- Screenshots go to Claude as part of your conversation. Anything visible on that display is included.
- On X11 any program in your session can read the screen and send input; FreeDive is no exception, and X11
  cannot keep other programs from doing the same.
- On Windows, input cannot reach windows that run as administrator (UIPI). That is a Windows protection.
- The safety gate is a heuristic. It catches the common destructive cases, not every possible harm. Watch
  what Drive does, and keep Esc in reach.

## Reporting

Please report vulnerabilities privately to the repository owner through GitHub (Security → Report a
vulnerability), not in a public issue. Problems in Freefall itself belong to
<https://github.com/walidboulanouar/freefall/security>.
