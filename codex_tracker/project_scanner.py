from __future__ import annotations

import hashlib
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .db import session, upsert_event, utc_now


IGNORE_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "node_modules",
    "data",
    ".mypy_cache",
    ".pytest_cache",
}


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for name in names:
            path = Path(base) / name
            if path.is_file():
                files.append(path)
    return files


def _git(args: list[str], cwd: Path) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=8,
            encoding="utf-8",
            errors="replace",
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def git_snapshot(root: Path) -> dict[str, str]:
    return {
        "branch": _git(["branch", "--show-current"], root),
        "status": _git(["status", "--short"], root),
        "diff_stat": _git(["diff", "--stat"], root),
    }


def scan_project(root: Path) -> dict[str, Any]:
    root = root.resolve()
    scanned_at = utc_now()
    files = _iter_files(root)
    changed = 0
    total_size = 0
    with session() as con:
        for path in files:
            stat = path.stat()
            total_size += stat.st_size
            rel = str(path.relative_to(root))
            mtime = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
            digest = _hash_file(path) if stat.st_size <= 5_000_000 else None
            previous = con.execute(
                "select size, mtime, sha256 from file_snapshots where project_path=? and file_path=?",
                (str(root), rel),
            ).fetchone()
            if not previous or previous["size"] != stat.st_size or previous["sha256"] != digest:
                changed += 1
            con.execute(
                """
                insert into file_snapshots(project_path, file_path, size, mtime, sha256, scanned_at)
                values (?, ?, ?, ?, ?, ?)
                on conflict(project_path, file_path) do update set
                    size=excluded.size,
                    mtime=excluded.mtime,
                    sha256=excluded.sha256,
                    scanned_at=excluded.scanned_at
                """,
                (str(root), rel, stat.st_size, mtime, digest, scanned_at),
            )

    git = git_snapshot(root)
    title = f"Project scan: {root.name}"
    summary = f"{len(files)} files scanned, {changed} changed since last snapshot."
    if git["status"]:
        summary += "\nGit status:\n" + git["status"][:1500]
    event_id = upsert_event(
        external_id=f"project-scan:{str(root).lower()}:{scanned_at}",
        source="project",
        event_type="scan",
        title=title,
        summary=summary,
        project_path=root,
        started_at=scanned_at,
        payload={
            "file_count": len(files),
            "changed_count": changed,
            "total_size": total_size,
            "git": git,
        },
    )
    return {
        "event_id": event_id,
        "project_path": str(root),
        "file_count": len(files),
        "changed_count": changed,
        "git": git,
    }
