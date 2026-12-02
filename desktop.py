"""Ink Mountain Studio as a desktop app: the FastAPI dashboard in a native macOS window.

Run directly:  .venv/bin/python desktop.py
Or double-click "Ink Mountain Studio.app" (built by tools/make_app.sh).
"""
from __future__ import annotations

import socket
import threading
import time
import urllib.request

import uvicorn
import webview

from dashboard.app import app

TITLE = "Ink Mountain Studio"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(port: int) -> uvicorn.Server:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):  # wait until the API answers
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/jobs", timeout=1)
            return server
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Dashboard server did not start")


def on_closing() -> bool:
    """Warn before quitting while a render or other job is still running."""
    from studio import jobs
    busy = [j["name"] for j in jobs.JOBS.values() if j["status"] in ("running", "queued")]
    if not busy:
        return True
    return window.create_confirmation_dialog(
        "Đang có tác vụ chạy",
        f"{len(busy)} tác vụ chưa xong ({busy[0]}…). Thoát bây giờ sẽ dừng chúng. Vẫn thoát?",
    )


if __name__ == "__main__":
    port = free_port()
    server = start_server(port)
    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(TITLE, f"http://127.0.0.1:{port}/", width=1440, height=920,
                                   min_size=(1024, 680), background_color="#0f1115")
    window.events.closing += on_closing
    webview.start()
    server.should_exit = True
