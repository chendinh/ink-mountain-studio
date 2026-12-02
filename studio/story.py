"""Writers' room: series bible → episode script → marketing pack."""
from __future__ import annotations

import json

from . import store
from .config import DATA
from .llm import generate
from .prompts import MARKETER, SCENE_DIRECTOR, SHOWRUNNER
from .schemas import EpisodeScript, MarketingPack, SeriesBible


def trope_library() -> dict:
    return json.loads((DATA / "tropes.json").read_text("utf-8"))


def create_series(brief: str, genre: str, tropes: list[str], inspirations: str = "", arcs: int = 4,
                  log=print) -> str:
    user = f"""Create a complete series bible.

Genre: {genre}
Tropes to combine (twist them!): {', '.join(tropes) or 'choose 3-4 strong ones'}
Creator brief (Vietnamese or English): {brief or '(none – surprise me with a highly bingeable premise)'}
Popular works the creator likes (extract ABSTRACT tropes/beats only, do not copy): {inspirations or '(none)'}

Plan {arcs} arcs (10-30 episodes each). 5-8 core characters, 4-8 locations, 7-10 cultivation realms.
art_style: a consistent Korean-manhwa / donghua illustration style prompt (e.g. "Korean manhwa webtoon
illustration, clean lineart, cel shading, dramatic rim lighting, rich saturated colours, cinematic composition,
highly detailed"). negative_prompt: things to avoid (text, watermark, extra fingers, deformed hands, blurry...)."""
    bible = generate(SeriesBible, SHOWRUNNER, user, effort="high", log=log)
    slug = store.save_bible(bible)
    log(f"[series] saved {slug}: {bible.title_vi} / {bible.title_en}")
    return slug


def _previous_context(slug: str, ep: int) -> str:
    lines = []
    for n in store.list_episodes(slug):
        if n >= ep:
            continue
        s = store.load_script(slug, n)
        lines.append(f"Ep {n} – {s.title_vi}: {s.summary_vi} | Cliffhanger: {s.cliffhanger_vi}")
    return "\n".join(lines[-12:]) or "(this is the first episode)"


def create_episode(slug: str, ep: int, minutes: int = 15, direction: str = "", log=print) -> EpisodeScript:
    bible = store.load_bible(slug)
    scenes = max(12, round(minutes * 60 / 9.5))
    user = f"""SERIES BIBLE (JSON):
{bible.model_dump_json()}

PREVIOUS EPISODES:
{_previous_context(slug, ep)}

TASK: Write episode {ep}. Target length ≈ {minutes} minutes of narration → about {scenes} scenes.
Continue directly from the last cliffhanger. Follow the arc plan.
Extra direction from the creator: {direction or '(none)'}"""
    script = generate(EpisodeScript, SCENE_DIRECTOR, user, effort="high", log=log)
    script.episode_no = ep
    for i, sc in enumerate(script.scenes, 1):
        sc.no = i
    store.save_script(slug, script)
    log(f"[episode] ep{ep:03d} '{script.title_vi}' – {len(script.scenes)} scenes")
    return script


def create_marketing(slug: str, ep: int, lang: str, log=print) -> MarketingPack:
    bible = store.load_bible(slug)
    script = store.load_script(slug, ep)
    language = "Vietnamese" if lang == "vi" else "English"
    title = bible.title_vi if lang == "vi" else bible.title_en
    scenes = "\n".join(f"{s.no}. {s.narration_vi if lang == 'vi' else s.narration_en}" for s in script.scenes)
    user = f"""Language: {language}
Series: {title} — {bible.logline_vi if lang == 'vi' else bible.logline_en}
Episode {ep}: {script.title_vi if lang == 'vi' else script.title_en}
Tropes: {', '.join(bible.tropes)}

Scene narration:
{scenes}

Create the YouTube marketing pack. Chapters: 4-8, first at scene 1."""
    pack = generate(MarketingPack, MARKETER, user, effort="medium", log=log)
    store.save_marketing(slug, ep, lang, pack)
    store.set_step(slug, ep, "marketing", "done", lang)
    return pack
