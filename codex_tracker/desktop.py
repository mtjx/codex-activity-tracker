from __future__ import annotations

import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from tkinter import BOTH, LEFT, X, Button, Frame, Label, Tk, messagebox

from .config import settings


BASE_URL = f"http://{settings.host}:{settings.port}"


def is_server_running() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((settings.host, settings.port)) == 0


class DesktopApp:
    def __init__(self) -> None:
        self.process: subprocess.Popen[str] | None = None
        self.root = Tk()
        self.root.title("Codex Tracker")
        self.root.geometry("420x250")
        self.root.minsize(390, 230)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.status = Label(self.root, text="正在检查本地服务...", anchor="w")
        self.status.pack(fill=X, padx=18, pady=(18, 8))

        Label(
            self.root,
            text="Codex Tracker",
            font=("Segoe UI", 18, "bold"),
            anchor="w",
        ).pack(fill=X, padx=18)
        Label(
            self.root,
            text="本地 Codex 行为记录、日历和项目进展视图",
            anchor="w",
        ).pack(fill=X, padx=18, pady=(4, 14))

        row = Frame(self.root)
        row.pack(fill=X, padx=18, pady=4)
        Button(row, text="打开日历页", command=lambda: self.open_url("/")).pack(
            side=LEFT, fill=X, expand=True, padx=(0, 6)
        )
        Button(row, text="打开项目页", command=lambda: self.open_url("/projects")).pack(
            side=LEFT, fill=X, expand=True, padx=(6, 0)
        )

        Button(self.root, text="重新检查服务", command=self.ensure_server).pack(
            fill=X, padx=18, pady=(12, 4)
        )
        Button(self.root, text="停止并退出", command=self.on_close).pack(
            fill=X, padx=18, pady=4
        )

        self.ensure_server()

    def ensure_server(self) -> None:
        if is_server_running():
            self.status.config(text=f"服务已运行：{BASE_URL}")
            return

        self.status.config(text="正在启动本地服务...")
        self.root.update_idletasks()
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        self.process = subprocess.Popen(
            [sys.executable, "-m", "codex_tracker.app"],
            cwd=str(settings.root_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=creationflags,
        )
        for _ in range(30):
            if is_server_running():
                self.status.config(text=f"服务已启动：{BASE_URL}")
                return
            time.sleep(0.2)
            self.root.update_idletasks()
        self.status.config(text="服务启动失败，请检查 Conda 环境或端口占用。")

    def open_url(self, path: str) -> None:
        self.ensure_server()
        if not is_server_running():
            messagebox.showerror("Codex Tracker", "本地服务未启动，无法打开页面。")
            return
        webbrowser.open(f"{BASE_URL}{path}")

    def on_close(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    DesktopApp().run()


if __name__ == "__main__":
    main()
