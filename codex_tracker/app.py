from __future__ import annotations

from pathlib import Path

import uvicorn
from fastapi import FastAPI, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from .codex_importer import import_codex_sessions
from .config import settings
from .db import (
    calendar_events,
    get_project,
    init_db,
    list_events,
    list_projects,
    project_events,
    stats,
    upsert_event,
)
from .project_scanner import scan_project


app = FastAPI(title=settings.app_name)
app.mount("/static", StaticFiles(directory=settings.root_dir / "static"), name="static")
templates = Jinja2Templates(directory=settings.root_dir / "templates")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        {"default_project": str(settings.default_project)},
    )


@app.get("/projects", response_class=HTMLResponse)
def projects_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "projects.html", {})


@app.get("/api/events")
def api_events(
    q: str = "",
    source: str = "",
    project_path: str = "",
    date: str = "",
    limit: int = Query(100, ge=1, le=500),
) -> dict[str, object]:
    return {
        "events": list_events(
            q=q,
            source=source,
            project_path=project_path,
            date_value=date,
            limit=limit,
        )
    }


@app.get("/api/calendar")
def api_calendar(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    q: str = "",
    source: str = "",
) -> dict[str, object]:
    return calendar_events(year=year, month=month, q=q, source=source)


@app.get("/api/projects")
def api_projects(q: str = "") -> dict[str, object]:
    projects = list_projects(q=q)
    return {"project_count": len(projects), "projects": projects}


@app.get("/api/projects/{project_id}")
def api_project(project_id: str) -> dict[str, object]:
    project = get_project(project_id)
    if project is None:
        return {"project": None, "events": []}
    return {"project": project, "events": project_events(project_id)}


@app.get("/api/stats")
def api_stats() -> dict[str, object]:
    return stats()


@app.post("/api/import/codex")
def api_import_codex(limit: int = Query(200, ge=1, le=5000)) -> dict[str, int]:
    return import_codex_sessions(limit=limit)


@app.post("/api/scan/project")
def api_scan_project(path: str = Form(default=str(settings.default_project))) -> dict[str, object]:
    return scan_project(Path(path))


@app.post("/api/events")
def api_create_event(
    title: str = Form(...),
    summary: str = Form(default=""),
    project_path: str = Form(default=""),
) -> RedirectResponse:
    upsert_event(
        external_id=None,
        source="manual",
        event_type="note",
        title=title,
        summary=summary,
        project_path=project_path or None,
    )
    return RedirectResponse("/", status_code=303)


def main() -> None:
    init_db()
    uvicorn.run("codex_tracker.app:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
