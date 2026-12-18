# FreeDive command grammar (Freefall v0.3.0)

FreeDive parses every line with Freefall's own parser (`freefall.commands.parse_line`), so the grammar is
exactly Freefall's. FreeDive's engine runs the input commands below; Freefall-only features (accessibility
element ids, the pointer lane, Guide drawings, task lists) are refused with a reason.

## Pointer

| Line | Effect |
|---|---|
| `move X Y` | move the pointer (with a held button: drag) |
| `click X Y` | left click; `click X Y right`, `click X Y middle`, `click X Y x2` (double), `x3` (triple) |
| `double X Y` | double click |
| `drag X1 Y1 X2 Y2` | press at X1 Y1, move in 8 steps, release at X2 Y2 |
| `scroll X Y DX DY` | move to X Y, then scroll. Pixels in screenshot space, 40 px per notch. `DY > 0` scrolls down, `DY < 0` up; `DX > 0` right |
| `hold mouse [left\|right\|middle]` / `release mouse` | press and keep a button down / let it go |

X and Y are pixels of the **last `observe` screenshot** (0,0 = top left). Points outside it are rejected.

## Keyboard

| Line | Effect |
|---|---|
| `type "text"` | types the text (up to 1000 characters per line). A line break inside asks the person first, because it presses Return |
| `press KEY` / `press MOD+KEY` | a key or a shortcut: `press return`, `press control+shift+t`, `press alt+f4` |
| `hold KEY` / `release KEY` / `release all` | keep a key down across lines, then release |

Key names: `a`-`z`, `0`-`9`, punctuation (`-`, `=`, `[`, `]`, `;`, `'`, `,`, `.`, `/`, `` ` ``, `\`),
`return` (enter), `tab`, `space`, `escape` (esc), `delete` (backspace), `forwarddelete` (del), `home`,
`end`, `pageup`, `pagedown`, `left`, `right`, `up`, `down`, `f1`-`f12`, `capslock`, `volumeup`,
`volumedown`, `mute`. Modifiers: `control` (ctrl), `shift`, `alt` (option, opt), `cmd` (super, win, meta).

## Other

| Line | Effect |
|---|---|
| `wait MS` | pause, up to 10000 ms |
| `open "Name"` | an app from the system menu (`.desktop` entries on Linux, Start menu shortcuts on Windows) |
| `open "Downloads"` | a user folder: Home, Desktop, Documents, Downloads, Music, Pictures, Videos, or an absolute folder path |
| `open "https://example.com"` | the default browser. `example.com` gets `https://`. `mailto:` opens a draft (subject and body only) |
| `say "..."`, `note "..."`, `done "..."` | no input; echoed back in the result |

## The safety gate (what asks, what is refused)

Freefall's `SafetyGate` runs offline (no model call) on every line:

- **Refused**: dangerous shell text typed anywhere (`sudo ...`, `rm -rf`, `curl ... | sh`, disabling Freefall's
  own checks, Windows deny rules such as Defender changes).
- **Asks the person**: shortcuts that quit or close (`control+w`, `control+q`, `alt+f4`), shortcuts that may send
  (`control+return`), deleting shortcuts, text with a line break, risky words on what is clicked.
- **Runs**: everything else.

In dry-run nothing is sent and nothing asks: the result says `would ask first: ...` instead.
