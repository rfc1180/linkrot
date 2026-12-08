"""CLI entrypoint for linkrot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .core import Fetcher, check_paths, format_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="linkrot",
        description="Fast concurrent dead-link checker for Markdown files and docs directories.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path(".")],
        help="Markdown files or directories to scan (default: current directory)",
    )
    parser.add_argument("--timeout", type=float, default=8.0, help="HTTP request timeout in seconds (default: 8.0)")
    parser.add_argument("--workers", type=int, default=8, help="Max concurrent HTTP workers (default: 8)")
    parser.add_argument("--offline", action="store_true", help="Check local relative links only (skip HTTP/HTTPS)")
    parser.add_argument(
        "--ignore-url",
        action="append",
        default=[],
        metavar="GLOB",
        help="Ignore links matching glob pattern (repeatable)",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output machine-readable JSON")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Optional[List[str]] = None, *, fetcher: Optional[Fetcher] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    for path in args.paths:
        if not path.exists():
            print(f"linkrot: path not found: {path}", file=sys.stderr)
            return 2

    report = check_paths(
        args.paths,
        timeout=args.timeout,
        workers=args.workers,
        offline=args.offline,
        ignore_globs=args.ignore_url,
        fetcher=fetcher,
    )

    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_report(report))

    return 1 if report.broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
