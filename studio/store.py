"""File-based storage for series and episodes (projects/<slug>/...)."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .config import LANGS, PROJECTS
from .schemas import EpisodeScript, MarketingPack, SeriesBible

STEPS = ["script", "images", "voice", "render", "marketing", "thumbnail", "published"]


def _read(p: Path, default=None):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def _write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def slugify(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-")
    return s or f"series-{int(time.time())}"


# ------------------------------------------------------------------ series
def series_dir(slug: str) -> Path:
    return PROJECTS / slug


def list_series() -> list[dict]:
    out = []
    for d in sorted(PROJECTS.iterdir()):
        if (d / "series.json").exists():
            b = _read(d / "series.json")
            out.append({"slug": d.name, "title_vi": b["title_vi"], "title_en": b["title_en"],
                        "genre": b.get("genre", ""), "episodes": len(list_episodes(d.name))})
    return out


def load_bible(slug: str) -> SeriesBible:
    return SeriesBible.model_validate(_read(series_dir(slug) / "series.json"))


def save_bible(b: SeriesBible) -> str:
    b.slug = slugify(b.slug)
    _write(series_dir(b.slug) / "series.json", b.model_dump())
    return b.slug


# ----------------------------------------------------------------- episodes
def ep_dir(slug: str, ep: int) -> Path:
    return series_dir(slug) / "episodes" / f"ep{ep:03d}"


def list_episodes(slug: str) -> list[int]:
    d = series_dir(slug) / "episodes"
    if not d.exists():
        return []
    return sorted(int(p.name[2:]) for p in d.iterdir() if p.name.startswith("ep") and (p / "script.json").exists())


def load_script(slug: str, ep: int) -> EpisodeScript:
    return EpisodeScript.model_validate(_read(ep_dir(slug, ep) / "script.json"))


def save_script(slug: str, s: EpisodeScript) -> None:
    _write(ep_dir(slug, s.episode_no) / "script.json", s.model_dump())
    set_step(slug, s.episode_no, "script", "done")


def load_marketing(slug: str, ep: int, lang: str) -> MarketingPack | None:
    d = _read(ep_dir(slug, ep) / "marketing" / f"{lang}.json")
    return MarketingPack.model_validate(d) if d else None


def save_marketing(slug: str, ep: int, lang: str, m: MarketingPack) -> None:
    _write(ep_dir(slug, ep) / "marketing" / f"{lang}.json", m.model_dump())


# ------------------------------------------------------------------- status
def status(slug: str, ep: int) -> dict:
    st = _read(ep_dir(slug, ep) / "status.json", {})
    for step in STEPS:
        for lang in ("all",) + LANGS:
            st.setdefault(f"{step}:{lang}", "todo")
    return st


def set_step(slug: str, ep: int, step: str, value: str, lang: str = "all") -> None:
    p = ep_dir(slug, ep) / "status.json"
    st = _read(p, {})
    st[f"{step}:{lang}"] = value
    st["updated"] = time.strftime("%Y-%m-%d %H:%M")
    _write(p, st)


def publish_info(slug: str, ep: int) -> dict:
    return _read(ep_dir(slug, ep) / "publish.json", {})


def save_publish_info(slug: str, ep: int, info: dict) -> None:
    _write(ep_dir(slug, ep) / "publish.json", info)
