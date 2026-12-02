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

CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "placeholder")  # gemini | openai | placeholder
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1.5")
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "edge")  # edge | elevenlabs

LANGS = ("vi", "en")


def env_status() -> dict:
    keys = ["ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY"]
    return {
        "keys": {k: bool(os.getenv(k)) for k in keys},
        "claude_model": CLAUDE_MODEL,
        "image_provider": IMAGE_PROVIDER,
        "tts_provider": TTS_PROVIDER,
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
