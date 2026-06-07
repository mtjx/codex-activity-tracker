from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import webbrowser
from tkinter import LEFT, X, Button, Frame, Label, Tk, messagebox

from .config import settings


BASE_URL = f"http://{settings.host}:{settings.port}"


def is_server_running() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((settings.host, settings.port)) == 0


def listening_pids() -> set[int]:
    if sys.platform != "win32":
        return set()

    result = subprocess.run(
        ["netstat", "-ano", "-p", "tcp"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    pids: set[int] = set()
    port_suffix = f":{settings.port}"
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        local_address, state, pid_text = parts[1], parts[3], parts[4]
        if state.upper() != "LISTENING" or not local_address.endswith(port_suffix):
            continue
        try:
            pids.add(int(pid_text))
        except ValueError:
            continue
    return pids


def process_command_line(pid: int) -> str:
    if sys.platform != "win32":
        return ""
    command = [
        "powershell",
        "-NoProfile",
        "-Command",
        (
            "Get-CimInstance Win32_Process "
            f"-Filter \"ProcessId={pid}\" | "
            "Select-Object -ExpandProperty CommandLine"
        ),
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=5,
    )
    return result.stdout.strip()


def is_codex_tracker_process(pid: int) -> bool:
    command_line = process_command_line(pid).lower()
    if not command_line:
        return False
    return "codex_tracker.app" in command_line or "codex_tracker\\app.py" in command_line


def kill_pid_tree(pid: int) -> bool:
    if sys.platform != "win32":
        return False
    result = subprocess.run(
        ["taskkill", "/PID", str(pid), "/T", "/F"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return result.returncode == 0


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

    def stop_server(self) -> None:
        stopped_pids: set[int] = set()
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
            stopped_pids.add(self.process.pid)

        for pid in listening_pids():
            if pid in stopped_pids or pid == os.getpid():
                continue
            if is_codex_tracker_process(pid):
                kill_pid_tree(pid)

    def on_close(self) -> None:
        self.status.config(text="正在停止本地服务...")
        self.root.update_idletasks()
        self.stop_server()
        if is_server_running():
            messagebox.showwarning(
                "Codex Tracker",
                "端口仍被占用，但占用进程不像 Codex Tracker，已跳过强制结束。",
            )
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    DesktopApp().run()


if __name__ == "__main__":
    main()
