"""`freedive mcp | doctor | version`."""

from __future__ import annotations

import argparse
import sys

from . import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freedive", description="FreeDive: screen and input for Claude Code")
    parser.add_argument("--version", action="version", version=f"freedive {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("mcp", help="serve MCP over stdio (Claude Code starts this)")
    doctor = sub.add_parser("doctor", help="check that FreeDive can see the screen and send input here")
    doctor.add_argument("--json", action="store_true", help="print the checks as JSON")
    sub.add_parser("version", help="print the version")
    args = parser.parse_args(argv)
    if args.command == "mcp":
        from .server import run

        run()
        return 0
    if args.command == "doctor":
        from .doctor import run as doctor_run

        return doctor_run(as_json=args.json)
    if args.command == "version":
        print(__version__)
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
