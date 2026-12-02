"""Tiny background job runner (one worker thread → jobs run in order, logs kept in memory + file)."""
from __future__ import annotations

import queue
import subprocess
import sys
import threading
import time
import traceback
import uuid

from .awake import keep_awake
from .config import ROOT

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

JOBS: dict[str, dict] = {}
_q: queue.Queue = queue.Queue()


def submit(name: str, fn, *args, **kwargs) -> str:
    jid = uuid.uuid4().hex[:8]
    JOBS[jid] = {"id": jid, "name": name, "status": "queued", "log": [], "created": time.strftime("%H:%M:%S")}
    _q.put((jid, fn, args, kwargs))
    return jid


def _worker():
    while True:
        jid, fn, args, kwargs = _q.get()
        job = JOBS[jid]
        job["status"] = "running"
        logf = (LOG_DIR / f"{time.strftime('%Y%m%d')}.log").open("a", encoding="utf-8")

        def log(msg: str):
            line = f"{time.strftime('%H:%M:%S')} {msg}"
            job["log"].append(line)
            logf.write(f"[{job['name']}] {line}\n"); logf.flush()

        try:
            with keep_awake():
                fn(*args, log=log, **kwargs)
            job["status"] = "done"
        except Exception as e:
            log(f"ERROR: {e}")
            logf.write(traceback.format_exc())
            job["status"] = "error"
        finally:
            logf.close()
            notify(job["name"], "Xong ✓" if job["status"] == "done" else "Lỗi – mở Ink Mountain để xem")


def notify(title: str, text: str) -> None:
    """macOS notification centre banner (no-op elsewhere)."""
    if sys.platform != "darwin":
        return
    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    subprocess.run(["osascript", "-e",
                    f'display notification "{esc(text)}" with title "Ink Mountain Studio" subtitle "{esc(title)}"'],
                   capture_output=True)


threading.Thread(target=_worker, daemon=True).start()
