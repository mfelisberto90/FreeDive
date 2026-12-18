#!/usr/bin/env python3
"""Start FreeDive's MCP server from the plugin. Standard library only.

Claude Code runs this with whatever Python it finds (`FREEDIVE_PYTHON`, else
`python3`). It finds the virtual environment the installer made and hands over
to it:

  Linux, Windows  ->  <venv python> -m freedive mcp        (FreeDive engine)
  macOS           ->  <venv>/bin/freefall mcp              (original Freefall,
                      talks to Freefall.app; FREEDIVE_ENGINE=freedive to use
                      the FreeDive engine with FREEDIVE_FAKE=1 instead)

Nothing is written to stdout: that is the MCP channel.
"""

import os
import subprocess
import sys


def home_dir(env=None, platform=None):
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if env.get("FREEDIVE_HOME"):
        return env["FREEDIVE_HOME"]
    if platform == "win32":
        base = env.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "FreeDive")
    if platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "FreeDive")
    base = env.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "freedive")


def venv_bin(home, name, platform=None):
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return os.path.join(home, "venv", "Scripts", name + ".exe")
    return os.path.join(home, "venv", "bin", name)


def command(env=None, platform=None):
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    home = home_dir(env, platform)
    python = venv_bin(home, "python", platform)
    if platform == "darwin" and env.get("FREEDIVE_ENGINE", "freefall") == "freefall":
        return [venv_bin(home, "freefall", platform), "mcp"]
    return [python, "-m", "freedive", "mcp"]


def main():
    cmd = command()
    if not os.path.exists(cmd[0]):
        sys.stderr.write(
            "FreeDive is not installed yet (no %s).\n"
            "In Claude Code run /freedive:setup, or run install.sh (Linux, macOS) or install.cmd (Windows)\n"
            "from the FreeDive folder, then restart Claude Code or reconnect it with /mcp.\n" % cmd[0]
        )
        return 1
    if sys.platform == "win32":
        # No exec on Windows: run it with our stdin and stdout and pass its exit code on.
        return subprocess.call(cmd)
    os.execv(cmd[0], cmd)
    return 1  # not reached


if __name__ == "__main__":
    sys.exit(main())
