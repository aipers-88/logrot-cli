"""Command line entry point for the logrot rotator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from logrot.rotate import RotationError, parse_size, run

EXIT_OK = 0
EXIT_ERROR = 1


def size_argument(text: str) -> int:
    """argparse adapter that turns rotation errors into usage errors."""
    try:
        return parse_size(text)
    except RotationError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="logrot",
        description="Rotate nginx access logs by size and gzip the closed files.",
    )
    parser.add_argument("--dir", required=True, type=Path, help="directory holding the live logs")
    parser.add_argument("--max-bytes", default="10M", type=size_argument, help="rotate at or above this size (default 10M)")
    parser.add_argument("--keep", default=7, type=int, help="archives to retain (default 7)")
    parser.add_argument("--pattern", default="*.log", help="glob used to find live logs (default *.log)")
    parser.add_argument("--dry-run", action="store_true", help="report the plan without touching files")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.keep < 0:
        parser.error("--keep must not be negative")
    try:
        report = run(
            directory=args.dir,
            max_bytes=args.max_bytes,
            keep=args.keep,
            pattern=args.pattern,
            dry_run=args.dry_run,
        )
    except RotationError as exc:
        print(f"logrot: {exc}", file=sys.stderr)
        return EXIT_ERROR
    payload = report.as_dict()
    if args.json:
        print(json.dumps(payload, indent=2))
        return EXIT_OK
    verb = "would rotate" if report.dry_run else "rotated"
    print(f"{verb} {len(payload['rotated'])} file(s), removed {len(payload['removed'])} archive(s)")
    for name in payload["rotated"]:
        print(f"  {name}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
