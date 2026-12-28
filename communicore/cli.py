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
    parser.add_argument("command", choices=["init", "doctor", "serve", "replay", "launch"])
    parser.add_argument("--config", type=Path, default=ROOT / "config.toml")
    parser.add_argument("--open", action="store_true", help="Open the dashboard after readiness")
    parser.add_argument("--no-build", action="store_true", help="Use an existing Angular build")
    parser.add_argument(
        "--roster",
        choices=("classic", "pavilion", "basil"),
        help="Use one of the included rosters for this command",
    )
    args = parser.parse_args()
    path = args.config.resolve()
    try:
        if args.command == "init":
            config.init(path)
            print(f"Saved {path}")
            return 0
        demo = args.command == "replay"
        if not path.exists():
            if demo:
                path = ROOT / "config.example.toml"
            elif args.command == "launch":
                config.init(path)
            else:
                parser.error("Run communicore init first.")
        settings = config.load(path)
        if args.roster:
            roster_path = config.builtin_roster(args.roster, ROOT)
            settings = replace(
                settings,
                roster=roster_path,
                avatars=ROOT / "assets" / "avatars",
            )
        people = roster.load(settings)
        print(f"Validated {len(people)} characters and {len(settings.workspaces)} project root(s).")
        if not demo:
            for warning in doctor.check(settings):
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
