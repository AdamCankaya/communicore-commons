"""Command line for source checkouts and editable installs."""
import argparse
import sys
from dataclasses import replace
from pathlib import Path

from . import config, doctor, roster
from .api import ROOT
from .launcher import build, serve


def main():
    parser = argparse.ArgumentParser(prog="communicore")
    parser.add_argument("command", choices=["init", "doctor", "serve", "demo", "replay", "launch"],
                        help="demo runs simulated activity (legacy alias: replay). launch starts Live Mode.")
    parser.add_argument("--config", type=Path, help="Defaults to config.example.toml in Demo Mode, config.toml otherwise")
    parser.add_argument("--open", action="store_true", help="Open the dashboard after readiness")
    parser.add_argument("--no-build", action="store_true", help="Use an existing Angular build")
    parser.add_argument(
        "--roster",
        choices=("classic", "pavilion", "basil"),
        help="Use one of the included rosters for this command",
    )
    args = parser.parse_args()
    demo = args.command in {"demo", "replay"}
    default_config = "config.example.toml" if demo else "config.toml"
    path = (args.config or ROOT / default_config).resolve()
    try:
        if args.command == "init":
            config.init(path)
            print(f"Saved {path}")
            return 0
        if not path.exists():
            if args.command == "launch":
                config.init(path)
            else:
                parser.error(f"Configuration file not found: {path}")
        settings = config.load(path)
        if args.roster:
            roster_path = config.builtin_roster(args.roster, ROOT)
            settings = replace(
                settings,
                roster=roster_path,
                avatars=ROOT / "assets" / "avatars",
            )
        people = roster.load(settings)
        if demo:
            print(f"Demo Mode - simulated activity with {len(people)} characters. Press Ctrl+C to stop.")
        else:
            print(f"Live Mode - validated {len(people)} characters and {len(settings.workspaces)} project(s).")
        if not demo:
            warnings = doctor.check(settings, check_port=True) if args.command == "doctor" else doctor.check(settings)
            for warning in warnings:
                print("Warning:", warning)
        if args.command == "doctor":
            return 0
        if (args.command == "launch" or demo) and not args.no_build:
            build()
        serve(settings, path.parent, demo, args.open or args.command == "launch")
        return 0
    except (ValueError, OSError, RuntimeError, TypeError) as exc:
        print(f"CommuniCore: {exc}", file=sys.stderr)
        return 1
