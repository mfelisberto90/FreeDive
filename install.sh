#!/usr/bin/env bash
# FreeDive installer for Linux and macOS.
#
#   ./install.sh               install or update, then register the plugin with Claude Code
#   ./install.sh --no-plugin   install the engine only (used by /freedive:setup)
#   ./install.sh --doctor      only run the checks
#   ./install.sh --uninstall   remove FreeDive's environment (and the plugin, if registered)
#   ./install.sh --yes         answer yes to every question
#   ./install.sh --voice       also set up voice (push-to-talk, speech-to-text on this computer)
#   ./install.sh --no-voice    skip the voice question
#
# No sudo. Everything goes into one folder you own:
#   Linux: ${XDG_DATA_HOME:-~/.local/share}/freedive     macOS: ~/Library/Application Support/FreeDive
# Override with FREEDIVE_HOME=/some/folder.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN=true
VOICE=ask
YES=false
ACTION=install
for arg in "$@"; do
  case "$arg" in
    --no-plugin) PLUGIN=false ;;
    --voice) VOICE=yes ;;
    --no-voice) VOICE=no ;;
    --yes|-y) YES=true ;;
    --doctor) ACTION=doctor ;;
    --uninstall) ACTION=uninstall ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

if [ -t 1 ]; then B=$'\033[1m'; G=$'\033[32m'; Y=$'\033[33m'; R=$'\033[31m'; C=$'\033[36m'; N=$'\033[0m'; else B=''; G=''; Y=''; R=''; C=''; N=''; fi
step() { printf '%s==>%s %s%s%s\n' "$C" "$N" "$B" "$*" "$N"; }
ok()   { printf '  %s✔%s %s\n' "$G" "$N" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$*"; }
die()  { printf '  %s✘ %s%s\n' "$R" "$*" "$N" >&2; exit 1; }
ask()  { # ask "question" -> 0 for yes
  $YES && return 0
  [ -t 0 ] || return 1
  local reply; read -r -p "  $1 [y/N] " reply; [[ "$reply" =~ ^[Yy] ]]
}

OS="$(uname -s)"
case "$OS" in
  Linux)  DEFAULT_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/freedive" ;;
  Darwin) DEFAULT_HOME="$HOME/Library/Application Support/FreeDive" ;;
  *) die "this installer is for Linux and macOS. On Windows run install.cmd" ;;
esac
FD_HOME="${FREEDIVE_HOME:-$DEFAULT_HOME}"
VENV="$FD_HOME/venv"
PY_VENV="$VENV/bin/python"

printf '\n%s  FreeDive%s  — Claude sees your screen and drives it, built on Freefall\n\n' "$B" "$N"

if [ "$ACTION" = doctor ]; then
  [ -x "$PY_VENV" ] || die "FreeDive is not installed yet: run ./install.sh"
  exec "$PY_VENV" -m freedive doctor
fi

if [ "$ACTION" = uninstall ]; then
  step "Removing FreeDive"
  if command -v claude >/dev/null 2>&1; then
    if claude plugin uninstall freedive@freedive >/dev/null 2>&1; then ok "plugin removed from Claude Code"; fi
    if claude plugin marketplace remove freedive >/dev/null 2>&1; then ok "marketplace removed"; fi
  fi
  if [ -d "$FD_HOME" ]; then
    if ask "Delete $FD_HOME (FreeDive's Python environment)?"; then
      rm -rf -- "$FD_HOME"
      ok "deleted $FD_HOME"
    else
      warn "kept $FD_HOME"
    fi
  fi
  exit 0
fi

# 1. Python 3.11+ ---------------------------------------------------------------
step "Looking for Python 3.11 or newer"
PY=""
for cand in python3.13 python3.12 python3.11 python3; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    PY="$(command -v "$cand")"; break
  fi
done
if [ -z "$PY" ]; then
  if [ "$OS" = Darwin ]; then
    die "Python 3.11+ not found. Install it from https://www.python.org/downloads/ or with 'brew install python@3.12', then run this again"
  fi
  die "Python 3.11+ not found. On Debian, Ubuntu or Mint: sudo apt install python3 python3-venv  (Fedora: sudo dnf install python3)"
fi
ok "$("$PY" --version) at $PY"
if ! "$PY" -c 'import venv, ensurepip' >/dev/null 2>&1; then
  die "Python's venv module is missing. On Debian, Ubuntu or Mint: sudo apt install python3-venv"
fi

# 2. Platform checks ------------------------------------------------------------
step "Checking this computer"
if [ "$OS" = Linux ]; then
  SESSION="${XDG_SESSION_TYPE:-unknown}"
  if [ "$SESSION" = wayland ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
    warn "Wayland session: FreeDive drives X11 only for now. Pick an X11/Xorg session at login to use it."
  elif [ -z "${DISPLAY:-}" ]; then
    warn "No DISPLAY: run Claude Code from a terminal inside your desktop session."
  else
    ok "X11 session on $DISPLAY"
  fi
  if command -v xdg-open >/dev/null 2>&1; then
    ok "xdg-open found (for open \"https://...\")"
  else
    warn "xdg-open not found: open \"...\" will not work"
  fi
else
  ok "macOS $(sw_vers -productVersion 2>/dev/null || echo)"
fi

# 3. Environment ----------------------------------------------------------------
step "Installing into $VENV"
mkdir -p "$FD_HOME"
if [ ! -x "$PY_VENV" ]; then
  "$PY" -m venv "$VENV"
  ok "created the Python environment"
else
  ok "reusing the existing environment"
fi
"$PY_VENV" -m pip install --quiet --disable-pip-version-check --upgrade pip
printf '  installing FreeDive and Freefall v0.3.0 (pinned), this can take a minute...\n'
"$PY_VENV" -m pip install --quiet --disable-pip-version-check --upgrade "$REPO_DIR/server"
ok "freedive $("$PY_VENV" -m freedive version)"

# 3b. Voice (optional) --------------------------------------------------------------
if [ "$VOICE" = ask ]; then
  if "$PY_VENV" -c 'import sounddevice, onnx_asr' >/dev/null 2>&1; then
    VOICE=yes  # already set up: keep it up to date
  elif [ "$OS" = Linux ] && ask "Set up voice? Hold Ctrl+Space anywhere and speak; speech is transcribed on this computer (downloads about 250 MB)"; then
    VOICE=yes
  else
    VOICE=no
  fi
fi
if [ "$VOICE" = yes ]; then
  step "Setting up voice"
  if [ "$OS" = Darwin ]; then
    warn "on macOS, use Freefall.app's own voice (FreeDive hands the Mac over to Freefall)"
  else
    # Read the list first: `ldconfig -p | grep -q` fails under pipefail when grep exits early.
    LIBS="$(ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null || true)"
    case "$LIBS" in
      *libportaudio.so.2*) ok "PortAudio found" ;;
      *) warn "the PortAudio library is missing. On Debian, Ubuntu or Mint: sudo apt install libportaudio2" ;;
    esac
    printf '  installing the microphone and speech-to-text packages...\n'
    "$PY_VENV" -m pip install --quiet --disable-pip-version-check --upgrade "$REPO_DIR/server[voice]"
    ok "voice packages installed"
    if "$PY_VENV" -m freedive voice install; then
      ok "speech model ready (nothing leaves this computer to transcribe)"
    else
      warn "the speech model did not download. Try later: $PY_VENV -m freedive voice install"
    fi
  fi
fi

# 4. macOS: the original Freefall app -------------------------------------------
if [ "$OS" = Darwin ]; then
  step "Freefall for Mac"
  if [ -d "/Applications/Freefall.app" ] || [ -d "$HOME/Applications/Freefall.app" ]; then
    ok "Freefall.app is installed"
  else
    warn "On macOS, FreeDive drives your Mac through the original Freefall app (Apple silicon, macOS 14+)."
    if ask "Install Freefall.app now with its official installer (checks the SHA-256)?"; then
      curl -fsSL https://walidboulanouar.github.io/freefall/install.sh | sh
    else
      warn "skipped. Later: curl -fsSL https://walidboulanouar.github.io/freefall/install.sh | sh"
    fi
  fi
fi

# 5. Claude Code plugin ---------------------------------------------------------
if $PLUGIN; then
  step "Adding the plugin to Claude Code"
  if command -v claude >/dev/null 2>&1; then
    claude plugin marketplace add "$REPO_DIR" >/dev/null 2>&1 || claude plugin marketplace update freedive >/dev/null 2>&1 || true
    if claude plugin install freedive@freedive >/dev/null 2>&1; then
      ok "plugin freedive@freedive installed"
    else
      if claude plugin update freedive@freedive >/dev/null 2>&1; then
        ok "plugin updated"
      else
        warn "could not install the plugin automatically. In Claude Code run: /plugin marketplace add $REPO_DIR  then  /plugin install freedive@freedive"
      fi
    fi
  else
    warn "the claude command was not found. In Claude Code run: /plugin marketplace add $REPO_DIR  then  /plugin install freedive@freedive"
  fi
fi

# 6. Checks ---------------------------------------------------------------------
step "Running the checks"
"$PY_VENV" -m freedive doctor || true

cat <<EOF

${G}${B}Done.${N} Restart Claude Code (or run /mcp to reconnect), then try:

  ${B}/freedive:look${N}                           what is on my screen?
  ${B}/freedive:do${N} open the Downloads folder   plan it in dry-run, then ask to drive
  ${B}/freedive:voice${N}                          hands-free: hold Ctrl+Space and speak

${B}Stop at any time:${N} press ${B}Esc twice${N}. Touching the mouse or keyboard pauses FreeDive.
EOF
