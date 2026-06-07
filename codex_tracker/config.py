from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    app_name: str = "Codex Tracker"
    host: str = "127.0.0.1"
    port: int = 8765
    root_dir: Path = ROOT_DIR
    data_dir: Path = ROOT_DIR / "data"
    db_path: Path = ROOT_DIR / "data" / "tracker.sqlite"
    codex_home: Path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    default_project: Path = ROOT_DIR


settings = Settings()
