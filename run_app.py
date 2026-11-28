"""DLD QuickDrop primary launcher."""

from __future__ import annotations

import argparse
import sys


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="DLD QuickDrop — Local-first iPhone to Windows Receiver")
    parser.add_argument("--minimized", action="store_true", help="Start minimized in system tray")
    parser.add_argument("--headless", action="store_true", help="Run HTTP receiver without GUI")
    parser.add_argument("--port", type=int, default=None, help="Override listening port")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run automated startup and health verification and exit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    from desktop.app import run_gui, run_headless, run_smoke_test

    if args.smoke_test:
        return run_smoke_test()
    if args.headless:
        return run_headless(port_override=args.port)
    return run_gui(start_minimized_arg=args.minimized, port_override=args.port)


if __name__ == "__main__":
    sys.exit(main())
