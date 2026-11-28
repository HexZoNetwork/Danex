#!/usr/bin/env python3
"""Danex feature pack CLI.

Usage:
    python3 scripts/danex_features.py list
    python3 scripts/danex_features.py freeze --action status
    python3 scripts/danex_features.py snapshot --input /path --json

Mutating commands return a plan unless ``--apply`` is passed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.feature_pack import registry  # noqa: E402
from scripts.feature_pack.common import Context, FeatureError  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--state-dir", default=os.environ.get("DANEX_FEATURE_STATE", "/var/lib/danex/features"))
    common.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    common.add_argument("--apply", action="store_true", help="execute a mutating action")
    common.add_argument("--dry-run", action="store_true", help="force plan mode")
    common.add_argument("--input")
    common.add_argument("--output")
    common.add_argument("--target")
    common.add_argument("--value")
    common.add_argument("--action")
    common.add_argument("--format", default="text")
    common.add_argument("--limit", type=int, default=100)
    common.add_argument("--since")
    common.add_argument("--until")
    common.add_argument("--expires")

    parser = argparse.ArgumentParser(prog="danex_features.py", description=__doc__)
    parser.add_argument("--state-dir", default=os.environ.get("DANEX_FEATURE_STATE", "/var/lib/danex/features"))
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", parents=[common], help="list all feature commands")
    sub.add_parser("manifest", parents=[common], help="print the feature manifest JSON")
    for entry in registry.metadata():
        sub.add_parser(entry["id"], parents=[common], help=entry["description"])
    return parser


def emit(result: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    print(result.get("message", ""))
    for key, value in result.items():
        if key in {"ok", "feature", "message"}:
            continue
        if isinstance(value, (dict, list)):
            print(f"{key}: {json.dumps(value, sort_keys=True)}")
        else:
            print(f"{key}: {value}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "list":
        entries = registry.metadata()
        if args.json or args.format == "json":
            print(json.dumps(entries, indent=2, sort_keys=True))
        else:
            for entry in entries:
                print(f"{entry['id']:24} {entry['category']:9} {entry['name']}")
        return 0
    if args.command == "manifest":
        print(json.dumps({"schema_version": 1, "features": registry.metadata()}, indent=2, sort_keys=True))
        return 0
    try:
        commands = registry.load_commands()
    except RuntimeError as exc:
        print(f"feature pack is incomplete: {exc}", file=sys.stderr)
        return 2
    command = commands.get(args.command)
    if command is None:
        print(f"unknown command: {args.command}", file=sys.stderr)
        return 2
    ctx = Context(
        feature=args.command,
        state_dir=Path(args.state_dir),
        apply=bool(args.apply and not args.dry_run),
        json_output=bool(args.json or args.format == "json"),
        input=args.input,
        output=args.output,
        target=args.target,
        value=args.value,
        action=args.action,
        format=args.format,
        limit=args.limit,
        since=args.since,
        until=args.until,
        expires=args.expires,
    )
    try:
        result = command(ctx)
    except FeatureError as exc:
        result = ctx.fail(str(exc))
    except Exception as exc:  # keep the CLI honest instead of a traceback
        result = ctx.fail(f"{type(exc).__name__}: {exc}")
    emit(result, ctx.json_output)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
