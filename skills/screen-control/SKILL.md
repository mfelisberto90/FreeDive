---
name: screen-control
description: Use when the person asks Claude to look at their screen or to do something in a desktop app with the mouse and keyboard ("click", "open the app", "fill in this form", "what's on my screen", "use my computer"), through the FreeDive plugin's MCP tools (observe, act, set_mode, stop, status; on macOS freefall_observe, freefall_act and the other freefall_* tools). Covers the observe-act loop, Freefall's command grammar, coordinates, dry-run vs Drive, approvals and when to hand back to the person.
version: 0.1.0
---

# Screen control with FreeDive

FreeDive gives you eyes and hands on the person's computer. Treat it as their machine, not a sandbox: every
real click lands in their apps. Work in small, verified steps.

## Which tools exist here

| Platform | Tools of the `freedive` MCP server |
|---|---|
| Linux (X11), Windows | `status`, `observe`, `act`, `set_mode`, `stop`, `listen` (FreeDive engine) |
| macOS | `freefall_observe`, `freefall_act`, `freefall_set_mode`, `freefall_stop`, `freefall_run_task`, ... (original Freefall, through Freefall.app) |

Same grammar on both. On macOS, Freefall.app must be open for real input; its modes are dry-run,
background, drive and guide, and Drive is granted in the app itself. The rest of this page uses the Linux and
Windows names.

## The loop

1. **`status`** once: mode, kill switch, platform. If it reports an error, tell the person in plain words
   and suggest `/freedive:doctor`.
2. **`observe`**: a screenshot of the display with the mouse pointer (`display: N` for another one). The JSON
   gives `width`, `height` and `cursor_in_screenshot`. **All coordinates you send are pixels of this
   screenshot.** Never reuse coordinates from an older screenshot after the screen changed.
3. **Plan 1 to 5 lines**, not a whole script. Aim at the centre of what you click.
4. **`act`** with those lines. It returns one result per line and, by default, a fresh screenshot.
   Read it before the next batch: did the click land? did a dialog open?
5. Repeat. Finish with `act(["done \"what was done\""])` and a one-line summary to the person.

## Modes and approvals

- **Permissions come first.** The first FreeDive call of a session asks the person one yes/no question covering
  Drive, typing without asking and voice. Call `status` before anything else so it appears at the start, not
  mid-task. If they allow it, those are not asked again (risky steps such as closing windows still ask); if they
  decline, each is asked when needed. `status` reports the outcome in `permissions`.

- FreeDive starts in **dry-run**: lines are parsed and checked, and the result says what *would* happen
  (`would: click 412 230 -> mouse_move(...)`). Use it to show your plan.
- **Drive** (real mouse and keyboard) needs `set_mode` with `"drive"`. The person approves it in a prompt from
  Claude Code. You cannot approve it, and you must not ask them to set `FREEDIVE_ALLOW_DRIVE` to skip it.
- Freefall's safety gate checks every line. **deny** (for example typing `sudo rm -rf /` into a terminal) stops
  the batch: do not try to rephrase around it. **confirm** (closing a window, Ctrl+Return that may send,
  multi-line text) makes FreeDive ask the person. If they decline, stop and ask what they want.
- **Focus guard**: FreeDive keeps acting on the window that was in front at your last `observe` (or that your
  own click brought forward). If another window jumps in front, often the Claude app itself while you write,
  it brings the target back first; if it cannot, the batch stops with "came to the front". Then `observe` and
  bring the right window forward yourself (click it, or its taskbar button). `observe` reports `window_in_front`:
  check it before typing.
- **Esc twice** (by the person) stops everything and returns to dry-run. **Touching the mouse or keyboard**
  pauses the batch. Either way: say so, `observe` again, and ask before continuing. Drive must be approved
  again after Esc twice.

## Voice

- `listen` waits until the person holds the talk key (Ctrl+Space by default) anywhere, speaks and lets go. It
  returns `{"heard": "..."}`: that is their request, from their own keyboard and microphone. `{"heard": null}`
  means nothing was said before the timeout: call it again.
- Speech is transcribed on the computer (Freefall's on-device Whisper). Expect small transcription slips; if
  a request is ambiguous, ask with `say` and `listen` again rather than guessing.
- With voice on, `say "..."` and `done "..."` lines are spoken aloud. Keep them to one short sentence.
- A stop word said alone ("stop", "pare", "para", "arrête", ...) halts the running batch at once. Do not resume
  that task unless they ask again.
- `/freedive:voice` runs the hands-free loop: listen → do → say → listen.

## Command grammar (Freefall)

```
move X Y                     click X Y [left|right|middle] [xN]     double X Y
drag X1 Y1 X2 Y2             scroll X Y DX DY   (DY > 0 scrolls down, ~40 px per notch)
type "text"                  press KEY[+KEY]    (press control+l, press return, press alt+tab)
hold KEY | release KEY       hold mouse [left|right|middle] | release mouse
wait MS  (max 10000)         open "Firefox" | open "Downloads" | open "https://example.com"
say "..." | note "..." | done "summary"
```

Keys: letters, digits, punctuation, `return`, `tab`, `space`, `escape`, `delete` (Backspace),
`forwarddelete` (Delete), `home`, `end`, `pageup`, `pagedown`, `up`/`down`/`left`/`right`, `f1`-`f12`,
modifiers `control`, `shift`, `alt` (`option`), `cmd` (= the Super/Windows key on Linux and Windows).
**On Linux and Windows, shortcuts use `control`**, not `cmd`: `press control+c`, `press control+t`.
Quote text; escape inner quotes as `\"`. See `references/command-grammar.md` for details and limits.

## Good habits

- Prefer the keyboard when it is reliable: `press control+l` then `type "https://..."` then `press return`
  beats hunting for the address bar.
- After `type` into a field, check the screenshot before pressing `return`.
- If a click misses twice, re-observe with a larger `max_width` (e.g. 1600) or zoom the app, instead of guessing.
- Scroll with the pointer over the area you want to scroll.
- `open` only takes web pages, folders that exist and apps from the system menu, never files or programs.
- Dialogs and pop-ups move things: always look at the latest screenshot.

## Hand back to the person (never do these yourself)

- Typing or reading out **passwords**, PINs, one-time codes, recovery phrases or API keys.
- Entering **payment** or bank details, confirming a purchase or a transfer.
- **CAPTCHAs** and other "are you a human" checks.
- Accepting terms, granting permissions or changing security settings, unless the person asked for exactly
  that step in this conversation.
- Anything the safety gate denied, or the person declined.

Say what is left for them in one line, and wait.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `observe` errors with "Wayland session" | FreeDive needs an X11 session on Linux: tell the person how to pick it at login |
| "is not installed yet" / server not connected | `/freedive:setup`, then `/mcp` to reconnect |
| clicks land a bit off | re-observe; check you used the latest screenshot's pixels; try `max_width: 1600` |
| "cannot show an approval prompt" | this client cannot ask the person: they must do that step themselves |
| typed characters come out wrong | the keyboard layout lacks them; FreeDive remaps a spare key, but some apps ignore that: paste instead |
