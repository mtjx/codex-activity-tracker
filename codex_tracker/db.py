from __future__ import annotations

import json
import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(settings.db_path)
    con.row_factory = sqlite3.Row
    con.execute("pragma journal_mode=wal")
    con.execute("pragma foreign_keys=on")
    return con


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    con = connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db() -> None:
    with session() as con:
        con.executescript(
            """
            create table if not exists events (
                id integer primary key autoincrement,
                external_id text unique,
                source text not null,
                event_type text not null,
                title text not null,
                summary text not null default '',
                project_path text,
                started_at text,
                ended_at text,
                created_at text not null,
                payload_json text not null default '{}'
            );

            create index if not exists idx_events_created_at on events(created_at desc);
            create index if not exists idx_events_source on events(source);
            create index if not exists idx_events_project_path on events(project_path);

            create table if not exists file_snapshots (
                id integer primary key autoincrement,
                project_path text not null,
                file_path text not null,
                size integer not null,
                mtime text not null,
                sha256 text,
                scanned_at text not null,
                unique(project_path, file_path)
            );

            create table if not exists app_state (
                key text primary key,
                value text not null,
                updated_at text not null
            );
            """
        )


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    payload = item.get("payload_json")
    if isinstance(payload, str):
        try:
            item["payload"] = json.loads(payload)
        except json.JSONDecodeError:
            item["payload"] = {}
    item.pop("payload_json", None)
    return item


def project_id_for_path(project_path: str) -> str:
    normalized = project_path.strip().lower().replace("\\", "/")
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:16]


def project_name_for_path(project_path: str) -> str:
    normalized = project_path.rstrip("\\/")
    name = Path(normalized).name
    return name or normalized


def upsert_event(
    *,
    external_id: str | None,
    source: str,
    event_type: str,
    title: str,
    summary: str = "",
    project_path: str | Path | None = None,
    started_at: str | None = None,
    ended_at: str | None = None,
    payload: dict[str, Any] | None = None,
) -> int:
    now = utc_now()
    payload_json = json.dumps(payload or {}, ensure_ascii=False, sort_keys=True)
    with session() as con:
        if external_id is None:
            cursor = con.execute(
                """
                insert into events (
                    external_id, source, event_type, title, summary, project_path,
                    started_at, ended_at, created_at, payload_json
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    None,
                    source,
                    event_type,
                    title[:240],
                    summary,
                    str(project_path) if project_path else None,
                    started_at,
                    ended_at,
                    now,
                    payload_json,
                ),
            )
            return int(cursor.lastrowid)
        con.execute(
            """
            insert into events (
                external_id, source, event_type, title, summary, project_path,
                started_at, ended_at, created_at, payload_json
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            on conflict(external_id) do update set
                source=excluded.source,
                event_type=excluded.event_type,
                title=excluded.title,
                summary=excluded.summary,
                project_path=excluded.project_path,
                started_at=excluded.started_at,
                ended_at=excluded.ended_at,
                payload_json=excluded.payload_json
            """,
            (
                external_id,
                source,
                event_type,
                title[:240],
                summary,
                str(project_path) if project_path else None,
                started_at,
                ended_at,
                now,
                payload_json,
            ),
        )
        row = con.execute("select id from events where external_id = ?", (external_id,)).fetchone()
        return int(row["id"])


def list_events(
    *,
    q: str = "",
    source: str = "",
    project_path: str = "",
    date_value: str = "",
    date_from: str = "",
    date_to: str = "",
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if q:
        clauses.append("(title like ? or summary like ? or payload_json like ?)")
        like = f"%{q}%"
        args.extend([like, like, like])
    if source:
        clauses.append("source = ?")
        args.append(source)
    if project_path:
        clauses.append("project_path = ?")
        args.append(project_path)
    if date_value:
        clauses.append("substr(coalesce(started_at, created_at), 1, 10) = ?")
        args.append(date_value)
    if date_from:
        clauses.append("substr(coalesce(started_at, created_at), 1, 10) >= ?")
        args.append(date_from)
    if date_to:
        clauses.append("substr(coalesce(started_at, created_at), 1, 10) <= ?")
        args.append(date_to)
    where = f"where {' and '.join(clauses)}" if clauses else ""
    args.append(limit)
    with session() as con:
        rows = con.execute(
            f"""
            select * from events
            {where}
            order by coalesce(started_at, created_at) desc
            limit ?
            """,
            args,
        ).fetchall()
    return [row_to_dict(row) for row in rows]


def calendar_events(
    *,
    year: int,
    month: int,
    q: str = "",
    source: str = "",
) -> dict[str, Any]:
    start = date(year, month, 1)
    next_month = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    end = next_month - timedelta(days=1)
    events = list_events(
        q=q,
        source=source,
        date_from=start.isoformat(),
        date_to=end.isoformat(),
        limit=1000,
    )
    days: dict[str, dict[str, Any]] = {}
    for event in events:
        stamp = (event.get("started_at") or event.get("created_at") or "")[:10]
        if not stamp:
            continue
        day = days.setdefault(
            stamp,
            {"date": stamp, "count": 0, "sources": {}, "items": []},
        )
        day["count"] += 1
        day["sources"][event["source"]] = day["sources"].get(event["source"], 0) + 1
        if len(day["items"]) < 4:
            day["items"].append(
                {
                    "id": event["id"],
                    "source": event["source"],
                    "event_type": event["event_type"],
                    "title": event["title"],
                    "project_path": event["project_path"],
                    "time": event.get("started_at") or event.get("created_at"),
                }
            )
    return {
        "year": year,
        "month": month,
        "days": sorted(days.values(), key=lambda item: item["date"]),
    }


def list_projects(q: str = "") -> list[dict[str, Any]]:
    clauses = ["project_path is not null", "project_path != ''"]
    args: list[Any] = []
    if q:
        clauses.append("(project_path like ? or title like ? or summary like ?)")
        like = f"%{q}%"
        args.extend([like, like, like])
    where = " and ".join(clauses)
    with session() as con:
        rows = con.execute(
            f"""
            select
                project_path,
                count(*) as event_count,
                sum(case when source = 'codex' then 1 else 0 end) as codex_count,
                sum(case when source = 'project' then 1 else 0 end) as scan_count,
                sum(case when source = 'manual' then 1 else 0 end) as manual_count,
                min(coalesce(started_at, created_at)) as first_seen_at,
                max(coalesce(started_at, created_at)) as last_seen_at
            from events
            where {where}
            group by project_path
            order by last_seen_at desc
            """,
            args,
        ).fetchall()
        projects: list[dict[str, Any]] = []
        for row in rows:
            latest = con.execute(
                """
                select title, summary, source, event_type, coalesce(started_at, created_at) as time
                from events
                where project_path = ?
                order by coalesce(started_at, created_at) desc
                limit 1
                """,
                (row["project_path"],),
            ).fetchone()
            project = dict(row)
            project["id"] = project_id_for_path(project["project_path"])
            project["name"] = project_name_for_path(project["project_path"])
            project["latest_event"] = dict(latest) if latest else None
            projects.append(project)
    return projects


def get_project(project_id: str) -> dict[str, Any] | None:
    for project in list_projects():
        if project["id"] == project_id:
            return project
    return None


def project_events(project_id: str, limit: int = 500) -> list[dict[str, Any]]:
    project = get_project(project_id)
    if not project:
        return []
    return list_events(project_path=project["project_path"], limit=limit)


def stats() -> dict[str, Any]:
    with session() as con:
        total = con.execute("select count(*) from events").fetchone()[0]
        by_source = con.execute(
            "select source, count(*) as count from events group by source order by count desc"
        ).fetchall()
        projects = con.execute(
            """
            select project_path, count(*) as count from events
            where project_path is not null and project_path != ''
            group by project_path order by count desc
            """
        ).fetchall()
    return {
        "total_events": total,
        "by_source": [dict(row) for row in by_source],
        "projects": [dict(row) for row in projects],
        "db_path": str(settings.db_path),
    }
