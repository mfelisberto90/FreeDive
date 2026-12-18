<p align="center">
  <img src="assets/banner.svg" alt="FreeDive: Claude sees your screen. You say what to do. It clicks." width="100%">
</p>

<p align="center">
  <a href="#install"><img src="https://img.shields.io/badge/install-one_command-06d6a0?style=for-the-badge" alt="Install in one command"></a>
  <img src="https://img.shields.io/badge/Claude_Code-plugin-d97706?style=for-the-badge" alt="Claude Code plugin">
  <img src="https://img.shields.io/badge/version-0.2.1-0d3b66?style=for-the-badge" alt="Version 0.2.1">
  <a href="#test-status-beta"><img src="https://img.shields.io/badge/status-beta%20%C2%B7%20testing-ffd166?style=for-the-badge" alt="Status: beta, in testing"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=for-the-badge" alt="MIT license"></a>
</p>
<p align="center">
  <img src="https://img.shields.io/badge/Linux-X11-FCC624?logo=linux&logoColor=black" alt="Linux X11">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/macOS-14%2B%20via%20Freefall.app-000000?logo=apple&logoColor=white" alt="macOS 14+ via Freefall.app">
  <img src="https://img.shields.io/badge/built_on-Freefall%20v0.3.0-5ad1e6" alt="Built on Freefall v0.3.0">
  <img src="https://img.shields.io/badge/works_with-your_Claude_Code_plan-d97706" alt="Works with your Claude Code plan">
  <img src="https://img.shields.io/badge/API_key-not_needed-06d6a0" alt="No API key needed">
</p>

<p align="center"><b>The open-source alternative to OpenAI Skydive that runs on your Claude Code plan. Speak or type; Claude does the clicking.</b></p>

**FreeDive** is a [Claude Code](https://claude.com/claude-code) plugin that lets Claude **see your screen and use
your mouse and keyboard**. You ask in plain words ("open the Downloads folder and sort it by date"), Claude looks
at a screenshot, plans a few steps, and FreeDive carries them out, through
[Freefall](https://github.com/walidboulanouar/freefall)'s command grammar and safety gate.

> [!TIP]
> ### ✨ Works with your Claude Code plan — no API key
> FreeDive runs on the **Claude Code plan you already have** (Pro, Max, Team, …). Claude itself looks at the
> screen and plans every step inside your normal Claude Code session, so there is **no API key to create and no
> separate model bill**. FreeDive only adds the local eyes, hands and brakes.
>
> Freefall on its own needs a model API key (or a local model) to plan. FreeDive hands that job to Claude Code.
> For voice you can use FreeDive's on-device push-to-talk, or Claude's own **Talk to Claude** voice call in the
> desktop app (beta on Pro, Max, Ultra and Team), which was tested driving FreeDive. See [Test status](#test-status-beta).

> [!NOTE]
> FreeDive is an independent project. It is **not affiliated with OpenAI or OpenAI Skydive, nor with Freefall** or
> its author. "Skydive" is named only to say what FreeDive is an alternative to. It builds on
> Freefall's MIT-licensed code (pinned to v0.3.0) and gives it a Claude Code front end. See [Credits](#credits).

---

## Contents

- [What you get](#what-you-get)
- [How it works](#how-it-works)
- [Platform support](#platform-support)
- [Install](#install)
- [Use it](#use-it)
- [Voice](#voice)
- [Permissions: asked once, up front](#permissions-asked-once-up-front)
- [Safety](#safety)
- [Tools and commands reference](#tools-and-commands-reference)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Uninstall](#uninstall)
- [Development](#development)
- [Credits](#credits)
- [Test status (beta)](#test-status-beta)

---

## What you get

<table>
<tr>
<td width="25%" valign="top">

### 👀 Eyes
`observe` takes a screenshot of the display your pointer is on, scaled to 1280 px, and hands it to Claude
together with its size and where the pointer is. Nothing is saved to disk.

</td>
<td width="25%" valign="top">

### 🖱️ Hands
`act` runs Freefall command lines such as `click 412 230`, `type "hello"` and `press control+t`. Claude's
screenshot pixels become screen coordinates, multi-monitor and HiDPI aware.

</td>
<td width="25%" valign="top">

### 🎙️ Voice
Hold **Ctrl+Space** in any app, speak, let go. Speech is transcribed **on your computer** and Claude does it.
Say **"pare"** to stop. Replies are spoken back.

</td>
<td width="25%" valign="top">

### 🛑 Brakes
**Dry-run first**. Drive only after **you** approve it. Risky lines **ask you**. Dangerous ones are
**refused**. Press **Esc twice** to stop everything; touching the mouse **pauses** it.

</td>
</tr>
</table>

| | |
|---|---|
| 💬 **Slash commands** | `/freedive:look`, `/freedive:do`, `/freedive:voice`, `/freedive:stop`, `/freedive:setup`, `/freedive:doctor` |
| 🧠 **Skill** | `screen-control` teaches Claude the observe → act loop, the grammar and when to hand back to you |
| 🔌 **MCP server** | `freedive`: `status`, `observe`, `act`, `set_mode`, `stop`, `listen` |
| ✅ **Permissions up front** | the first use in a session asks once for Drive, typing and voice, then gets out of your way |
| 🧰 **Installers** | `install.sh` (Linux, macOS) and `install.cmd` (Windows): no sudo, no admin |
| 🩺 **Doctor** | `freedive doctor` checks capture, input and the kill switch, and tells you the fix in plain words |

---

## How it works

<p align="center"><img src="assets/loop.svg" alt="observe, Claude plans, safety gate, act, then a fresh screenshot" width="100%"></p>

```mermaid
flowchart LR
    U(["🧑 You<br/>'rename these files'"]) --> CC["Claude Code<br/>(your subscription)"]
    CC -- "observe" --> FD
    CC -- "act ['click 412 230', ...]" --> FD
    subgraph FD["🔌 FreeDive MCP server (local, stdio)"]
        direction TB
        P["Freefall parser<br/><code>commands.parse_line</code>"] --> G{"Freefall safety gate<br/><code>SafetyGate</code>"}
        G -- allow --> E["Freefall event planner<br/><code>act.events.plan_events</code>"]
        G -- confirm --> ASK["Prompt in Claude Code<br/>(you decide)"]
        ASK -- yes --> E
        G -- deny --> X(["stopped"])
        E --> M{"mode"}
        M -- dry-run --> D["'would: mouse_move(...)'"]
        M -- drive --> B["OS backend"]
    end
    B --> L["🐧 Linux X11<br/>mss + XTest"]
    B --> W["🪟 Windows<br/>mss + SendInput"]
    K["⌨️ Esc ×2 / your input"] -. stops / pauses .-> B
```

<details>
<summary><b>One request, step by step (sequence diagram)</b></summary>

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant Claude as Claude Code
    participant FD as FreeDive
    participant OS as Your desktop
    You->>Claude: /freedive:do open the Downloads folder
    Claude->>FD: status
    Claude->>FD: observe
    FD->>OS: screenshot (in memory)
    FD-->>Claude: JPEG + {"width":1280,"height":720}
    Claude->>FD: act ["open \"Downloads\""]   (dry-run)
    FD-->>Claude: would open folder Downloads
    Claude->>FD: set_mode drive
    FD->>You: "Let Claude use your mouse and keyboard?"
    You-->>FD: Allow
    Claude->>FD: act ["open \"Downloads\""]
    FD->>OS: xdg-open ~/Downloads
    FD-->>Claude: ok + fresh screenshot
    Claude-->>You: Done: the Downloads folder is open.
```

</details>

### What FreeDive reuses from Freefall, and what it adds

| Piece | Comes from |
|---|---|
| Command grammar and parser | **Freefall** `freefall.commands` |
| Safety gate (allow / confirm / deny), kill switch logic | **Freefall** `freefall.safety` |
| Screenshot → screen mapping, command → OS events | **Freefall** `freefall.act.mapping`, `freefall.act.events` |
| Windows: DPI awareness, monitors, SendInput, Esc ×2 hooks | **Freefall** `freefall.act.windows`, `freefall.capture.displays_win`, `freefall.act.interrupt` |
| Screen capture (mss) | **Freefall** `freefall.capture.backends` |
| macOS: everything (Freefall.app + `freefall mcp`) | **Freefall** |
| Linux X11 input (XTest), pointer and Esc ×2 monitor | **FreeDive** `platforms/x11.py` |
| Drive approval and confirmations as Claude Code prompts (MCP elicitation) | **FreeDive** `server.py` |
| The session: fresh-screenshot rule, takeover pause, `open` for apps/folders/URLs | **FreeDive** `engine.py`, `opener.py` |
| Plugin, skill, commands, installers, doctor | **FreeDive** |

> Why not just Freefall's own MCP server? In Freefall v0.3.0, `freefall mcp` acts for real only through the
> **Mac** app. On Linux its Python side cannot capture the screen, and on Windows and Linux the headless clients
> refuse Drive mode. FreeDive fills exactly that gap, and on macOS it hands over to the original.

---

## Platform support

| | 🐧 Linux | 🪟 Windows | 🍎 macOS |
|---|---|---|---|
| **Engine** | FreeDive (X11) | FreeDive (Freefall's Windows code) | Original Freefall (`freefall mcp` + Freefall.app) |
| **See the screen** | ✅ mss | ✅ mss, per-monitor DPI | ✅ ScreenCaptureKit |
| **Mouse and keyboard** | ✅ XTest | ✅ SendInput | ✅ via Freefall.app (Background or Drive) |
| **Esc twice to stop** | ✅ polling monitor | ✅ low-level hooks | ✅ Freefall.app |
| **Requirements** | X11 session, Python 3.11+ | Windows 10/11, Python 3.11+, Git | Apple silicon, macOS 14+, Freefall.app |
| **Status** | ✅ tested: real X11 backend on a virtual X server (clicks, drag, scroll, accented typing into a real window, Esc ×2), doctor on a Cinnamon X11 desktop | 🧪 beta: installer and tests run in CI, needs real-desktop testing | 🧪 beta: follows Freefall's own support |

> [!IMPORTANT]
> **Wayland is not supported yet** on Linux. Pick the X11/Xorg session on your login screen
> ("Cinnamon", "Ubuntu on Xorg", "Plasma (X11)"…). `freedive doctor` tells you which one you are in.

---

## Install

You need **Claude Code** and **Python 3.11+** (the Windows installer can install Python for you with winget).

### Option A — one command from a clone (recommended)

The installer sets up the engine **and** registers the plugin with Claude Code.

<table>
<tr><th>🐧 Linux / 🍎 macOS</th><th>🪟 Windows (PowerShell or cmd)</th></tr>
<tr>
<td>

```bash
git clone https://github.com/mfelisberto90/FreeDive.git
cd FreeDive && ./install.sh --voice
```

</td>
<td>

```powershell
git clone https://github.com/mfelisberto90/FreeDive.git
cd FreeDive; .\install.cmd -Voice
```

</td>
</tr>
</table>

Then **restart Claude Code** and type `/freedive:look`, or `/freedive:voice` to talk to it.
Leave out `--voice` / `-Voice` to skip voice (the installer then asks; voice downloads about 250 MB).

> This repository is private: `git clone` works once you are signed in to GitHub on that computer
> (`gh auth login`, or Git Credential Manager on Windows).

### Option B — from inside Claude Code

```text
/plugin marketplace add mfelisberto90/FreeDive
/plugin install freedive@freedive
/freedive:setup
```

`/freedive:setup` runs the right installer for your system and explains the result. Then run `/mcp` and
reconnect **freedive** (on Windows, restart Claude Code instead).

> [!TIP]
> **Private repository?** Claude Code clones marketplaces with your own git credentials. Use an SSH key on
> GitHub, or run `gh auth login` and then `gh auth setup-git`. Without an SSH key, also set
> `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` before starting Claude Code.

### What the installer does

```mermaid
flowchart TD
    A["./install.sh  or  install.cmd"] --> B{"Python 3.11+?"}
    B -- no --> B1["Tells you how to install it<br/>(Windows: offers winget)"]
    B -- yes --> C["Creates a private venv<br/>Linux: ~/.local/share/freedive<br/>macOS: ~/Library/Application Support/FreeDive<br/>Windows: %LOCALAPPDATA%\FreeDive"]
    C --> D["pip install FreeDive + Freefall v0.3.0<br/>(pinned commit, exact dependency pins)"]
    D --> E{"OS"}
    E -- macOS --> E1["Offers Freefall.app's official installer"]
    E -- Windows --> E2["Sets the FREEDIVE_PYTHON user variable"]
    E -- Linux --> F
    E1 --> F["Registers the plugin with Claude Code<br/>claude plugin marketplace add + install"]
    E2 --> F
    F --> G["freedive doctor"]
```

- **No sudo, no administrator rights.** Everything goes into one folder you own (override with `FREEDIVE_HOME`).
- **Pinned.** Freefall is installed from one reviewed commit (`8fc22dd`, tag v0.3.0), with its own exact pins.
- **Idempotent.** Run it again to update. `--no-plugin` (`-NoPlugin`) installs only the engine.

<details>
<summary><b>Linux: packages you might need</b></summary>

FreeDive needs no compiler. If the installer says Python's `venv` module is missing:

| Distribution | Command |
|---|---|
| Debian, Ubuntu, Linux Mint | `sudo apt install python3 python3-venv` |
| Fedora | `sudo dnf install python3` |
| Arch | `sudo pacman -S python` |

`open "..."` uses `xdg-open` for web pages and folders, and `gtk-launch` (or `gio`) for apps.

</details>

<details>
<summary><b>macOS: Freefall.app</b></summary>

On macOS, FreeDive's MCP server is the original `freefall mcp`, which drives your Mac through **Freefall.app**
(Apple silicon, macOS 14+). The installer offers Freefall's official installer, which checks the SHA-256 first:

```bash
curl -fsSL https://walidboulanouar.github.io/freefall/install.sh | sh
```

Then open Freefall.app, grant it Screen Recording, Accessibility and Microphone (to **Freefall**, not to your
terminal), and keep it running. Its menu-bar popover chooses Background or Drive.

</details>

---

## Use it

| You type | Claude does |
|---|---|
| `/freedive:look` | describes what is on your screen |
| `/freedive:look is there an update notification?` | answers a question about the screen |
| `/freedive:do open the Downloads folder` | plans in dry-run, asks for Drive, does it, shows the result |
| `/freedive:do in Firefox, search for the weather in Lisbon` | uses the keyboard where it is reliable, checks each step |
| `/freedive:stop` | releases everything and goes back to dry-run |

Or just ask in plain words: *"click the blue Save button"*, *"scroll down and tell me the total"*. The
`screen-control` skill kicks in on its own.

### What a session looks like

```text
You     /freedive:do open the Downloads folder
Claude  ● freedive · status    mode=dry-run, kill switch ready (Esc twice)
        ● freedive · observe   1280×720 screenshot of display 1
        ● freedive · act       open "Downloads"
          └ mode=dry-run · would open folder Downloads
        Plan: open your Downloads folder. May I drive?
        ● freedive · set_mode  drive
          ┌──────────────────────────────────────────────────────────┐
          │ Let Claude use your real mouse and keyboard through        │
          │ FreeDive for this session? Press Esc twice at any time.    │
          │                                       [ Decline ] [ Allow ]│
          └──────────────────────────────────────────────────────────┘
        ● freedive · act       open "Downloads"
          └ mode=drive · opened folder Downloads   (+ fresh screenshot)
        Done: your Downloads folder is open in the file manager.
```

### The command grammar

FreeDive speaks **Freefall's** line grammar. Coordinates are pixels of the last screenshot.

```text
move X Y                     click X Y [left|right|middle] [xN]     double X Y
drag X1 Y1 X2 Y2             scroll X Y DX DY   (DY > 0 scrolls down)
type "text"                  press KEY[+KEY]    (press control+l, press return)
hold KEY | release KEY       hold mouse [left|right|middle] | release mouse
wait MS                      open "Firefox" | open "Downloads" | open "https://example.com"
say "..." | note "..." | done "summary"
```

Full reference with every key name and limit: [skills/screen-control/references/command-grammar.md](skills/screen-control/references/command-grammar.md).

---

## Voice

<p align="center"><img src="assets/voice.svg" alt="Hold Ctrl+Space, speak, let go: on-device speech-to-text, Claude acts, FreeDive answers out loud" width="100%"></p>

Type `/freedive:voice` once. From then on, in **any** app:

1. **Hold Ctrl+Space** and say what you want: *"abre o Chrome e pesquisa skydive"*.
2. **Let go.** A notification shows what was heard. The words are transcribed **on your computer** with
   Freefall's on-device Whisper (no key, nothing uploaded) and go to Claude as your request.
3. Claude does it on screen and **says the result out loud** (`spd-say` on Linux, SAPI on Windows).
4. Say **"pare"**, **"para"** or **"stop"** on its own at any time: the running batch stops at once.

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant FD as FreeDive (local)
    participant Claude as Claude Code
    participant OS as Your desktop
    Claude->>FD: listen (waits)
    You->>FD: hold Ctrl+Space · "open the Downloads folder" · release
    FD->>FD: Whisper on this computer (~2 s)
    FD-->>Claude: {"heard": "open the Downloads folder"}
    Claude->>FD: observe / act ["open \"Downloads\"", "say \"Downloads is open\""]
    FD->>OS: opens the folder
    FD-->>You: 🔊 "Downloads is open"
    Claude->>FD: listen (waits for the next one)
```

| | |
|---|---|
| **Talk key** | Ctrl+Space (the same as Freefall). Change it with `FREEDIVE_VOICE_KEY`, e.g. `super+space` |
| **Speech model** | `whisper:small` (250 MB, ~2 s per request on a laptop CPU). `whisper:turbo` (1.1 GB) is more accurate: `freedive voice install whisper:turbo` and `FREEDIVE_VOICE_MODEL=whisper:turbo` |
| **Languages** | detected automatically (Portuguese, English, Spanish, French, …). Force one with `FREEDIVE_VOICE_LANGUAGE=pt` |
| **Stop words** | Freefall's list, whole utterance only: "pare", "para", "parar", "stop", "arrête", "توقف", … ("pare de rolar" is a request, not a stop) |
| **Privacy** | The microphone is open **only while you hold the key**. Audio never leaves the computer and is never saved |
| **Try it** | `~/.local/share/freedive/venv/bin/freedive voice test` (hold the key, speak, see the transcript) |

### Or talk to Claude itself (voice call)

Claude Code's desktop app has its own voice call: the **Talk to Claude** button (five vertical bars) in the
message box. Claude listens, **answers out loud** and passes your requests to the session, so it can use
FreeDive's tools while you talk. Tested here: "look at my screen", "open my browser", "open YouTube and look for
a kitten video", "scroll down a bit", "close the two YouTube tabs", "open Claude", "end the call".

| | Claude's voice call | FreeDive push-to-talk |
|---|---|---|
| Conversation | natural back-and-forth, Claude's voice | one request at a time, system voice |
| Recognition | very good | good, small slips (whisper:small) |
| Where the audio goes | Anthropic's servers | stays on your computer |
| Plans | beta on Pro, Max, Ultra, Team | any plan |
| Start it | the Talk to Claude button | `/freedive:voice`, then hold Ctrl+Space |

Do not run both at once: FreeDive's spoken `say` replies would talk over Claude. Approval prompts still appear
on screen during a call.

> [!NOTE]
> **Why a listen loop and not "voice anywhere, any time"?** Claude Code has no stable way for a plugin to start a
> new request in your conversation by itself (*Channels* do that, but they are a terminal-only research preview).
> So `/freedive:voice` keeps Claude listening: it waits in `listen`, acts, and listens again. Stop the loop
> with Esc in Claude Code, or by saying *"sair"* / *"that's all"*.

> [!NOTE]
> Freefall v0.3.0 defaults to the `parakeet:v3` model, but the revision it pins has since been removed from
> Hugging Face (and so has `canary`). Freefall refuses files that do not match its hashes, so FreeDive defaults
> to `whisper:small`, which still matches.

---

## Permissions: asked once, up front

The **first** time FreeDive is used in a session (any command, or Claude calling `status`), Claude Code shows
**one question**:

```text
┌──────────────────────────────────────────────────────────────────────┐
│ FreeDive — permissions for this session, asked once so nothing       │
│ interrupts you later:                                                │
│ • Mouse and keyboard (Drive): Esc twice stops it; the mouse pauses it│
│ • Typing without asking each time                                    │
│ • Voice: listen while you hold Ctrl+Space (transcribed locally)      │
│ Risky steps (closing windows, sending, deleting) still ask.          │
│                                         ☐ Allow all three  [Submit]  │
└──────────────────────────────────────────────────────────────────────┘
```

Allow it and the task runs without interruptions. Decline it and each permission is asked on its own, only
when it is needed. If the question is dismissed or cannot be shown, it is asked again on the next call (twice at
most). What still asks, every time: **risky steps** that Freefall's safety gate flags (closing a window, shortcuts
that send, deleting). **Esc twice** revokes Drive (asked again next time); `/freedive:stop` goes back to dry-run.

> It is one yes/no on purpose: in testing, Claude Code's desktop app showed single yes/no prompts but cancelled
> a form with three separate checkboxes before it was seen.

The `/freedive:do` and `/freedive:voice` commands also pre-approve FreeDive's own tools, so Claude Code does not
ask "Allow tool?" for each `observe` or `act`. To allow them everywhere, add this rule with `/permissions`:
`mcp__plugin_freedive_freedive__*`.

---

## Safety

FreeDive acts on **your real computer**. It is built to fail closed.

| Layer | What it does |
|---|---|
| 🧪 **Dry-run by default** | Every session starts in dry-run: lines are parsed and checked and the result says what *would* happen. Nothing is sent. |
| ✋ **You approve Drive** | Real input needs `set_mode drive`, which shows **you** a prompt in Claude Code (MCP elicitation). Claude cannot answer it. A client that cannot show prompts gets a refusal. |
| 🚦 **Freefall's safety gate** | Every line, before it runs. **Deny**: dangerous shell text typed anywhere (`sudo …`, `rm -rf`, `curl … \| sh`). **Confirm** (asks you): closing or quitting (`control+w`, `alt+f4`), shortcuts that may send (`control+return`), deleting shortcuts, text with line breaks, and text with spaces (a space would press a focused button, and FreeDive cannot see which element has focus). For that last one only, the prompt offers **"don't ask again this session"**. |
| 🛑 **Esc twice** | Within one second: stops the batch, releases held keys and buttons, drops back to dry-run. Drive must be approved again. Drive refuses to start if the kill switch cannot run. |
| 🎯 **Focus guard** | FreeDive remembers which window its actions go to (the one in front at the last screenshot, then whatever its own clicks bring forward). If another window jumps in front, a chat app that updates, a notification or the approval prompt itself, FreeDive brings the target back before the next click or key. If it can't, it **stops** instead of typing into the wrong window. |
| 🖐️ **Your input wins** | Moving the mouse or typing while FreeDive acts pauses the batch. It needs a fresh screenshot to continue. |
| 🖼️ **Fresh screenshot rule** | `act` refuses without a screenshot, with one older than 3 minutes, or with coordinates outside it. |
| 📂 **Narrow `open`** | Web pages (http, https, mailto), existing folders and apps from the system menu only. Never files or arbitrary programs. |
| 🔐 **No secrets** | The skill tells Claude to hand passwords, codes, payments and CAPTCHAs back to you. |
| 🏠 **Local only** | The MCP server talks to Claude Code over stdio. No port, no telemetry. Screenshots go only to Claude, in your conversation, and are never written to disk. |

> [!WARNING]
> Screenshots of your screen are sent to Claude as part of the conversation, like any image you paste.
> Close windows with private content you do not want in the chat before using `/freedive:look` or `/freedive:do`.

Also see [SECURITY.md](SECURITY.md).

---

## Tools and commands reference

### MCP tools (`freedive` server, Linux and Windows)

| Tool | Arguments | Returns |
|---|---|---|
| `status` | — | mode, Drive approval, kill switch, held keys, backend, version |
| `observe` | `display?` (number), `max_width?` (320–2560, default 1280) | JSON `{seq, width, height, display, displays, cursor_in_screenshot, mode}` + JPEG |
| `act` | `lines` (≤ 25 command lines), `observe_after?` (default `true`) | one result per line (`ok:` / `would:` / `STOPPED:`), then a fresh screenshot |
| `set_mode` | `mode`: `"dry-run"` or `"drive"` | `{mode}`; Drive asks you first |
| `stop` | — | releases held input, back to dry-run |
| `listen` | `timeout_s?` (default 120, max 600) | `{"heard": "..."}` when you spoke while holding the talk key, else `{"heard": null}`. Asks for the microphone if voice is off |

On macOS the same server name exposes Freefall's own tools: `freefall_observe`, `freefall_act`,
`freefall_run_task`, `freefall_task_status`, `freefall_tasks`, `freefall_decide`, `freefall_point`,
`freefall_stop`, `freefall_set_mode`.

### Slash commands

| Command | Purpose |
|---|---|
| `/freedive:setup` | install or update the engine for this OS, then run the checks |
| `/freedive:doctor` | run the checks and explain every problem |
| `/freedive:look [question]` | screenshot and describe, or answer the question |
| `/freedive:do <task>` | do a task: dry-run plan, Drive with your approval, verify each step |
| `/freedive:voice [task]` | hands-free loop: hold Ctrl+Space, speak, Claude does it and answers out loud |
| `/freedive:stop` | stop now |

---

## Configuration

Set these in your environment **before** starting Claude Code.

| Variable | Default | Meaning |
|---|---|---|
| `FREEDIVE_HOME` | per OS (see [Install](#what-the-installer-does)) | where the installer puts FreeDive's venv |
| `FREEDIVE_MAX_WIDTH` | `1280` | default screenshot width sent to Claude |
| `FREEDIVE_ALLOW_DRIVE` | unset | `1` pre-approves Drive (no prompt). Only for clients that cannot show prompts. Confirmations of risky lines still apply |
| `FREEDIVE_PYTHON` | `python3` | Python that starts the launcher (the Windows installer sets it) |
| `FREEDIVE_ENGINE` | `freefall` on macOS | `freedive` uses FreeDive's engine on macOS (only with `FREEDIVE_FAKE=1` for now) |
| `FREEDIVE_FAKE` | unset | `1` uses a fake screen and records input instead of sending it: for demos and tests |
| `FREEDIVE_VOICE_KEY` | `ctrl+space` | the push-to-talk key (`ctrl`, `alt`, `shift`, `super` + a key) |
| `FREEDIVE_VOICE_MODEL` | `whisper:small` | on-device speech model (`freedive voice models` lists them) |
| `FREEDIVE_VOICE_LANGUAGE` | detect | force a language, e.g. `pt` |
| `FREEDIVE_SPEAK` | `1` | `0` turns off spoken replies |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/mcp` shows **freedive** as failed | Run `/freedive:setup` (or `./install.sh`), then reconnect it in `/mcp`. On Windows, restart Claude Code |
| "this is a Wayland session" | Log out and pick the X11/Xorg session at the login screen |
| "no graphical session (DISPLAY is not set)" | Start Claude Code from a terminal inside your desktop, not over SSH |
| "cannot show an approval prompt" | Your client cannot show MCP prompts. Do that step yourself, or set `FREEDIVE_ALLOW_DRIVE=1` for Drive |
| Everything is "declined" in `claude -p` | Headless runs cancel every approval prompt. Use FreeDive in an interactive session |
| `/plugin marketplace add` fails for the private repo | Set up git credentials: SSH key, or `gh auth login` + `gh auth setup-git` (+ `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`) |
| "came to the front and FreeDive could not bring … back" | The focus guard stopped a batch: another window kept the front. Close or minimise it, then ask Claude to continue |
| Clicks land slightly off | Ask Claude to observe again; try `max_width: 1600`. On Windows, check display scaling is the same on all monitors |
| Characters typed wrong (accents, symbols) | FreeDive remaps a spare key for characters missing from your layout; a few apps ignore that. Paste instead |
| Windows: `SendInput failed … (UIPI)` | The target window runs as administrator. Windows blocks input into it from a normal process |
| Windows: `py`/`python` not found | Re-run `install.cmd` and accept the winget offer, or install Python 3.12 from python.org with "Add to PATH" |
| The installer cannot clone Freefall | It needs `git` and access to github.com |
| "Ctrl+Space is already used by another program" | Pick another key: `FREEDIVE_VOICE_KEY=super+space`, then restart Claude Code |
| Voice hears nothing | Check the microphone in your sound settings; run `freedive voice test`; hold the keys **while** you speak |
| "No module named sounddevice/onnx_asr" or no speech model | Re-run the installer with `--voice` (Windows: `-Voice`), or `freedive voice install` |
| Linux: "PortAudio library not found" | `sudo apt install libportaudio2` |

Run `/freedive:doctor` (or `./install.sh --doctor`, `install.cmd -Doctor`) for a full check.

---

## Uninstall

```bash
./install.sh --uninstall          # Linux, macOS
```

```powershell
.\install.cmd -Uninstall          # Windows
```

This removes the plugin from Claude Code, the `FREEDIVE_PYTHON` variable (Windows) and, after asking, FreeDive's
folder. Freefall.app on macOS is not touched.

---

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e "server[dev]"
.venv/bin/pytest -q server/tests          # fake screen, fake input: safe anywhere
claude plugin validate .                   # manifest, marketplace, commands, skill
claude --plugin-dir .                      # try the plugin without installing it
FREEDIVE_FAKE=1 .venv/bin/freedive doctor  # the engine with a fake screen
```

Repository layout:

```text
FreeDive/
├── .claude-plugin/
│   ├── plugin.json           plugin manifest
│   └── marketplace.json      this repo is its own marketplace
├── .mcp.json                 starts server/launch.py
├── commands/                 /freedive:look, do, stop, setup, doctor
├── skills/screen-control/    the observe → act skill + grammar reference
├── server/
│   ├── launch.py             stdlib launcher: finds the venv, picks the engine per OS
│   ├── src/freedive/
│   │   ├── server.py         MCP tools + approval prompts (elicitation)
│   │   ├── engine.py         session: parse → gate → plan → post, kill switch, takeover
│   │   ├── opener.py         open "app | folder | https://…"
│   │   ├── doctor.py         freedive doctor
│   │   └── platforms/        x11.py (Linux), windows.py, base.py (+ fake)
│   └── tests/                pytest, no real screen or input
├── install.sh                Linux + macOS installer
├── install.ps1 / install.cmd Windows installer
└── assets/                   banner and diagrams
```

CI (`.github/workflows/ci.yml`) runs the tests on Linux and Windows, drives the real X11 backend on Xvfb
(typing into a real Tk window included), checks the plugin files, and runs the Windows installer end to end on a
clean runner. To run the live X11 tests yourself, use a virtual X server: they move the pointer.

```bash
FREEDIVE_X11_LIVE=1 xvfb-run -a -s "-screen 0 1600x900x24" .venv/bin/pytest -q server/tests/test_x11_live.py
```

---

## Credits

- **[Freefall](https://github.com/walidboulanouar/freefall)** by the Freefall contributors (MIT) — the
  command grammar, safety gate, event planner, Windows input and capture code, and the whole macOS experience.
  FreeDive pins v0.3.0. Please report Freefall bugs to Freefall, and FreeDive bugs here.
- **[Claude Code](https://claude.com/claude-code)** plugins, skills and MCP.
- [python-xlib](https://github.com/python-xlib/python-xlib) for X11, [mss](https://github.com/BoboTiG/python-mss) for screenshots.

FreeDive is released under the [MIT license](LICENSE). See [NOTICE.md](NOTICE.md) for third-party notices.

---

## Test status (beta)

> [!WARNING]
> **FreeDive is in beta, in a testing phase.** It has been tested on one real Linux desktop and in CI; Windows and
> macOS have not been tested on real machines yet. It acts on your real computer: start in dry-run, keep **Esc**
> in reach, and please report anything odd in the issues. Version **0.2.1**, last tested **2026-12-18**.

### ✅ Tested on a real desktop (Linux, Cinnamon, X11), with Claude Code's desktop app

| Area | What was tried | Result |
|---|---|---|
| Install | `./install.sh --voice`: venv, pinned Freefall, plugin registration, speech model, doctor | ✅ all checks green |
| Seeing the screen | `/freedive:look` describes the screen | ✅ |
| Drive | open Chrome, pick a profile (Claude asked which one), switch tabs, click into Google and type | ✅ |
| Focus guard | the Claude app jumped in front mid-task | 🛠️ a typed word landed in Claude's message box in 0.1.0 (not sent); fixed in 0.1.1, focus is restored or the batch stops |
| Takeover | the person moved the mouse during a batch | ✅ the batch paused, as designed |
| Permissions up front | one question at the first call of a session | ✅ in 0.2.1 (a three-checkbox form in 0.2.0 was cancelled by the app before it showed) |
| FreeDive voice | hold Ctrl+Space, "abra a pasta Downloads", release | ✅ transcribed on the computer in 1.8 s, folder opened, reply spoken aloud |
| Claude's voice call | look at the screen, open the browser, YouTube search, scroll twice, close two tabs, back to Claude, end call | ✅ FreeDive's tools worked through the call |
| Stop | `/freedive:stop`, back to dry-run | ✅ |

### ✅ Tested automatically (CI on every push)

| Job | Covers |
|---|---|
| Tests on Linux and Windows (Python 3.11, 3.12) | session, safety gate, approvals, focus guard, voice queue and stop words, MCP server end to end (fake screen and input) |
| Linux engine on a virtual X server | real X11 backend: clicks, drag, scroll, typing `Olá, ação ç € ü!` into a real window, Esc twice, focus guard with a window manager, the Ctrl+Space grab |
| Windows installer end to end | `install.cmd` on a clean Windows runner, environment, `FREEDIVE_PYTHON`, doctor |
| Plugin files and shell scripts | plugin manifest, commands and skill front matter, shellcheck |

Speech-to-text was also checked on Freefall's sample recordings (English, French, Arabic, stop words).

### 🧪 Not tested yet

- **Windows** on a real desktop (input, Esc twice, push-to-talk, the voice call).
- **macOS** (FreeDive hands over to Freefall.app there).
- **Wayland** (not supported: FreeDive refuses to drive and says how to switch to X11).
- Claude Code in a **terminal** (CLI) instead of the desktop app.
- Multiple monitors with different scaling.

### Known limits

- Recognition slips with `whisper:small` ("da Loads" for "Downloads"); `whisper:turbo` is more accurate.
- Freefall's default speech model (`parakeet:v3`) can no longer be downloaded; FreeDive uses Whisper instead.
- Typing text with spaces asks once per session, because FreeDive cannot see which field has focus.
- Claude Code's voice call is a beta feature of the desktop app; its audio is processed by Anthropic.
- Screenshots go to Claude as part of your conversation: close private windows first.
