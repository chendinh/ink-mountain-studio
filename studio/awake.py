"""Keep the Mac awake while long jobs run (render, images, voice), then let it sleep again.

Uses macOS's built-in `caffeinate`: -i blocks idle sleep, -m keeps the disk awake, -s blocks system sleep
while on AC power. The display may still turn off. Closing the laptop lid still sleeps the Mac
(unless it is plugged in with an external display), so leave the lid open for overnight renders.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from contextlib import contextmanager


@contextmanager
def keep_awake():
    exe = shutil.which("caffeinate") if sys.platform == "darwin" else None
    proc = subprocess.Popen([exe, "-ims"]) if exe else None
    try:
        yield
    finally:
        if proc:
            proc.terminate()
            proc.wait()
