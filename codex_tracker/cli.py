from __future__ import annotations

import argparse
import json
from pathlib import Path

from .codex_importer import import_codex_sessions
from .db import init_db
from .project_scanner import scan_project


def main() -> None:
    parser = argparse.ArgumentParser(description="Codex Tracker CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    import_parser = sub.add_parser("import-codex", help="Import Codex session JSONL files")
    import_parser.add_argument("--limit", type=int, default=500)

    scan_parser = sub.add_parser("scan-project", help="Scan a project directory")
    scan_parser.add_argument("path", nargs="?", default=".")

    args = parser.parse_args()
    init_db()

    if args.command == "import-codex":
        print(json.dumps(import_codex_sessions(limit=args.limit), ensure_ascii=True))
    elif args.command == "scan-project":
        print(json.dumps(scan_project(Path(args.path)), ensure_ascii=True))


if __name__ == "__main__":
    main()
