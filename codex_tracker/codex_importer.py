from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import settings
from .db import session, upsert_event


TEXT_KEYS = {"text", "content", "message", "input", "output"}


def _to_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(_to_text(item) for item in value if _to_text(item)).strip()
    if isinstance(value, dict):
        parts: list[str] = []
        for key, child in value.items():
            if key in TEXT_KEYS or key == "parts":
                text = _to_text(child)
                if text:
                    parts.append(text)
        return " ".join(parts).strip()
    return ""


def _walk_text(obj: Any, role_hint: str | None = None) -> list[tuple[str | None, str]]:
    found: list[tuple[str | None, str]] = []
    if isinstance(obj, dict):
        role = obj.get("role") or obj.get("author") or role_hint
        for key, value in obj.items():
            if key in TEXT_KEYS:
                text = _to_text(value)
                if text:
                    found.append((str(role) if role else None, text))
            elif isinstance(value, (dict, list)):
                found.extend(_walk_text(value, str(role) if role else role_hint))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_walk_text(item, role_hint))
    return found


def _find_timestamp(rows: list[dict[str, Any]], fallback_path: Path) -> str:
    for row in rows:
        for key in ("timestamp", "created_at", "time", "started_at"):
            value = row.get(key)
            if isinstance(value, str) and value:
                return value
    return datetime.fromtimestamp(fallback_path.stat().st_mtime, timezone.utc).isoformat()


def _find_project(rows: list[dict[str, Any]]) -> str | None:
    keys = ("cwd", "workdir", "current_working_directory", "project_path")
    for row in rows:
        stack: list[Any] = [row]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                for key, value in item.items():
                    if key in keys and isinstance(value, str) and value:
                        return value
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(item, list):
                stack.extend(item)
    return None


def _extract_commands(rows: list[dict[str, Any]]) -> list[str]:
    commands: list[str] = []
    for row in rows:
        text = json.dumps(row, ensure_ascii=False)
        if "shell_command" not in text and '"command"' not in text:
            continue
        stack: list[Any] = [row]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                command = item.get("command")
                if isinstance(command, str) and command not in commands:
                    commands.append(command[:500])
                stack.extend(v for v in item.values() if isinstance(v, (dict, list)))
            elif isinstance(item, list):
                stack.extend(item)
    return commands[:30]


def _summarize_texts(texts: list[tuple[str | None, str]]) -> tuple[str, str, list[str]]:
    user_texts = [text for role, text in texts if role and "user" in role.lower()]
    if not user_texts:
        user_texts = [text for _, text in texts]
    cleaned = [text.replace("\r", " ").replace("\n", " ").strip() for text in user_texts]
    cleaned = [
        text
        for text in cleaned
        if text
        and not text.startswith("<environment_context>")
        and not text.startswith("<developer_context>")
    ]
    title = cleaned[0][:120] if cleaned else "Codex session"
    summary = "\n".join(cleaned[:5])[:1200]
    return title, summary, cleaned[:10]


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                rows.append(item)
    return rows


def import_codex_sessions(codex_home: Path | None = None, limit: int | None = None) -> dict[str, int]:
    home = codex_home or settings.codex_home
    sessions_dir = home / "sessions"
    if not sessions_dir.exists():
        return {"imported": 0, "skipped": 0}

    paths = sorted(
        sessions_dir.rglob("*.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if limit:
        paths = paths[:limit]

    imported = 0
    skipped = 0
    for path in paths:
        rows = _load_jsonl(path)
        if not rows:
            skipped += 1
            continue
        texts = _walk_text(rows)
        title, summary, user_messages = _summarize_texts(texts)
        started_at = _find_timestamp(rows, path)
        project = _find_project(rows)
        commands = _extract_commands(rows)
        normalized_path = os.path.normcase(str(path))
        external_id = f"codex-session:{normalized_path}"
        with session() as con:
            con.execute(
                "delete from events where external_id like ? and external_id != ?",
                (f"codex-session:{normalized_path}:%", external_id),
            )
        upsert_event(
            external_id=external_id,
            source="codex",
            event_type="session",
            title=title,
            summary=summary,
            project_path=project,
            started_at=started_at,
            payload={
                "session_file": str(path),
                "line_count": len(rows),
                "user_messages": user_messages,
                "commands": commands,
            },
        )
        imported += 1
    return {"imported": imported, "skipped": skipped}
