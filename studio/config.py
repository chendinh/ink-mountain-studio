"""Paths, env and channel configuration."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PROJECTS = ROOT / "projects"
CHANNELS_DIR = ROOT / "channels"
DATA = ROOT / "data"
ASSETS = ROOT / "assets"
PROJECTS.mkdir(exist_ok=True)

ENV_FILE = ROOT / ".env"
LANGS = ("vi", "en")

# Non-secret settings and their defaults. Read through setting() at call time, so a change saved from the
# app's Settings page applies immediately without restarting.
DEFAULTS = {
    "CLAUDE_MODEL": "claude-opus-5-5",
    "IMAGE_PROVIDER": "placeholder",      # gemini | openai | placeholder
    "GEMINI_IMAGE_MODEL": "gemini-2.5-flash-image",
    "OPENAI_IMAGE_MODEL": "gpt-image-1.5",
    "TTS_PROVIDER": "edge",               # edge | elevenlabs
    "ELEVENLABS_MODEL": "eleven_multilingual_v2",
}
SECRET_KEYS = ["ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY"]


def setting(name: str) -> str:
    return os.getenv(name) or DEFAULTS.get(name, "")


def save_env(updates: dict[str, str | None]) -> None:
    """Write settings into .env (keeping comments/other lines) and apply them to this process.
    A value of None or "" removes the key."""
    lines = ENV_FILE.read_text("utf-8").splitlines() if ENV_FILE.exists() else []
    done = set()
    out = []
    for line in lines:
        name = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if name in updates:
            done.add(name)
            val = updates[name]
            out.append(f"{name}={val}" if val else f"{name}=")
        else:
            out.append(line)
    for name, val in updates.items():
        if name not in done:
            out.append(f"{name}={val or ''}")
    ENV_FILE.write_text("\n".join(out) + "\n", "utf-8")
    ENV_FILE.chmod(0o600)  # readable by this user only
    for name, val in updates.items():
        if val:
            os.environ[name] = val
        else:
            os.environ.pop(name, None)


def env_status() -> dict:
    return {
        "keys": {k: bool(os.getenv(k)) for k in SECRET_KEYS},
        "claude_model": setting("CLAUDE_MODEL"),
        "image_provider": setting("IMAGE_PROVIDER"),
        "tts_provider": setting("TTS_PROVIDER"),
    }


def load_channels() -> dict[str, dict]:
    out = {}
    for f in sorted(CHANNELS_DIR.glob("*.json")):
        c = json.loads(f.read_text("utf-8"))
        out[c["id"]] = c
    return out


def channel_for_lang(lang: str) -> dict:
    for c in load_channels().values():
        if c["language"] == lang:
            return c
    raise KeyError(f"No channel configured for language {lang}")


def save_channel(channel: dict) -> None:
    (CHANNELS_DIR / f"{channel['id']}.json").write_text(
        json.dumps(channel, ensure_ascii=False, indent=2), "utf-8"
    )
