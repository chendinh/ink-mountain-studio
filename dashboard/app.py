"""Ink Mountain Studio dashboard – run with ./run.sh then open http://localhost:8765"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import List, Optional

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from studio import images, jobs, keys, pipeline, publish, render, store, story, thumbnail, tts, youtube
from studio.config import DATA, LANGS, PROJECTS, ROOT, env_status, load_channels, save_channel
from studio.llm import generate
from studio.schemas import Scene

app = FastAPI(title="Ink Mountain Studio")
STATIC = Path(__file__).parent / "static"
app.mount("/files", StaticFiles(directory=PROJECTS), name="files")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
PREVIEW = ROOT / "logs" / "preview"; PREVIEW.mkdir(parents=True, exist_ok=True)
CAL = DATA / "calendar.json"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


def _url(p: Path) -> str | None:
    return f"/files/{p.relative_to(PROJECTS).as_posix()}?v={int(p.stat().st_mtime)}" if p.exists() else None


def _ep_summary(slug: str, ep: int) -> dict:
    s = store.load_script(slug, ep)
    out = store.ep_dir(slug, ep) / "output"
    return {"ep": ep, "title_vi": s.title_vi, "title_en": s.title_en, "scenes": len(s.scenes),
            "status": store.status(slug, ep), "publish": store.publish_info(slug, ep),
            "videos": {l: _url(out / f"{l}.mp4") for l in LANGS},
            "thumb": _url(out / "thumb_vi_1.jpg") or _url(images.scene_image_path(slug, ep, 1))}


# ------------------------------------------------------------------ overview
@app.get("/api/overview")
def overview():
    series = store.list_series()
    eps = []
    for s in series:
        for n in store.list_episodes(s["slug"]):
            e = _ep_summary(s["slug"], n); e["slug"] = s["slug"]; e["series"] = s["title_vi"]
            eps.append(e)
    return {"env": env_status(), "channels": load_channels(), "series": series, "episodes": eps,
            "jobs": [{k: j[k] for k in ("id", "name", "status", "created")} for j in list(jobs.JOBS.values())[-15:]]}


@app.get("/api/tropes")
def tropes():
    return story.trope_library()


# -------------------------------------------------------------------- series
class SeriesReq(BaseModel):
    brief: str = ""
    genre: str = "tu tiên"
    tropes: List[str] = []
    inspirations: str = ""
    arcs: int = 4


@app.post("/api/series")
def create_series(r: SeriesReq):
    return {"job": jobs.submit("Tạo series mới", lambda log: story.create_series(
        r.brief, r.genre, r.tropes, r.inspirations, r.arcs, log=log))}


@app.get("/api/series/{slug}")
def get_series(slug: str):
    b = store.load_bible(slug).model_dump()
    b["character_refs"] = {c["id"]: _url(images.char_ref_path(slug, c["id"])) for c in b["characters"]}
    b["episodes"] = [_ep_summary(slug, n) for n in store.list_episodes(slug)]
    return b


@app.put("/api/series/{slug}")
def save_series(slug: str, data: dict = Body(...)):
    from studio.schemas import SeriesBible
    b = SeriesBible.model_validate(data); b.slug = slug
    store.save_bible(b)
    return {"ok": True}


@app.get("/api/series/{slug}/ep/{ep}")
def get_episode(slug: str, ep: int):
    s = store.load_script(slug, ep).model_dump()
    out = store.ep_dir(slug, ep) / "output"
    for sc in s["scenes"]:
        sc["image"] = _url(images.scene_image_path(slug, ep, sc["no"]))
        sc["audio"] = {l: _url(tts.audio_dir(slug, ep, l) / f"s{sc['no']:03d}.wav") for l in LANGS}
    s["status"] = store.status(slug, ep)
    s["publish"] = store.publish_info(slug, ep)
    s["marketing"] = {l: (m.model_dump() if (m := store.load_marketing(slug, ep, l)) else None) for l in LANGS}
    s["outputs"] = sorted([{"name": p.name, "url": _url(p)} for p in out.glob("*") if p.is_file()],
                          key=lambda x: x["name"]) if out.exists() else []
    return s


class RunReq(BaseModel):
    step: str
    lang: str = "vi"
    minutes: int = 15
    direction: str = ""
    scenes: Optional[List[int]] = None
    force: bool = False


@app.post("/api/series/{slug}/ep/{ep}/run")
def run_step(slug: str, ep: int, r: RunReq):
    name = f"ep{ep:03d} · {r.step}" + (f" · {r.lang}" if r.step in {"voice", "render", "marketing", "thumbnail", "shorts"} else "")
    steps = {
        "script": lambda log: story.create_episode(slug, ep, r.minutes, r.direction, log=log),
        "charrefs": lambda log: images.make_character_refs(slug, force=r.force, log=log),
        "images": lambda log: images.make_scene_images(slug, ep, only=r.scenes, force=r.force, log=log),
        "voice": lambda log: tts.make_voice(slug, ep, r.lang, force=r.force, log=log),
        "render": lambda log: render.render(slug, ep, r.lang, log=log),
        "marketing": lambda log: story.create_marketing(slug, ep, r.lang, log=log),
        "thumb_art": lambda log: thumbnail.make_thumb_base(slug, ep, r.lang, log=log),
        "thumbnail": lambda log: thumbnail.make_episode_thumbnails(slug, ep, r.lang, log=log),
        "shorts": lambda log: pipeline.render_shorts(slug, ep, r.lang, log=log),
        "produce": lambda log: pipeline.produce(slug, ep, minutes=r.minutes, direction=r.direction, log=log),
    }
    if r.step not in steps:
        raise HTTPException(400, "unknown step")
    return {"job": jobs.submit(name, steps[r.step])}


@app.put("/api/series/{slug}/ep/{ep}/scene/{no}")
def edit_scene(slug: str, ep: int, no: int, data: dict = Body(...)):
    s = store.load_script(slug, ep)
    for i, sc in enumerate(s.scenes):
        if sc.no == no:
            old = sc
            new = Scene.model_validate({**sc.model_dump(), **data, "no": no})
            s.scenes[i] = new
            store.save_script(slug, s)
            # narration changed → stale audio
            for l in LANGS:
                if getattr(old, f"narration_{l}") != getattr(new, f"narration_{l}"):
                    (tts.audio_dir(slug, ep, l) / f"s{no:03d}.wav").unlink(missing_ok=True)
            return {"ok": True}
    raise HTTPException(404)


@app.get("/api/series/{slug}/ep/{ep}/sheet/{lang}")
def sheet(slug: str, ep: int, lang: str):
    try:
        return publish.upload_sheet(slug, ep, lang)
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.post("/api/series/{slug}/ep/{ep}/publish")
def mark_published(slug: str, ep: int, data: dict = Body(...)):
    info = store.publish_info(slug, ep)
    info[data["lang"]] = {"url": data.get("url", ""), "date": data.get("date") or time.strftime("%Y-%m-%d"),
                          "title": data.get("title", "")}
    store.save_publish_info(slug, ep, info)
    store.set_step(slug, ep, "published", "done", data["lang"])
    return {"ok": True}


# ---------------------------------------------------------------------- jobs
@app.get("/api/jobs")
def list_jobs():
    return [{k: j[k] for k in ("id", "name", "status", "created")} for j in reversed(list(jobs.JOBS.values()))]


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    if jid not in jobs.JOBS:
        raise HTTPException(404)
    return jobs.JOBS[jid]


# ------------------------------------------------------------------ settings
@app.get("/api/settings")
def get_settings():
    return keys.status()


@app.put("/api/settings")
def put_settings(updates: dict = Body(...)):
    try:
        keys.save(updates)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return keys.status()


@app.post("/api/settings/test/{name}")
def test_setting(name: str):
    return keys.test(name)


# ------------------------------------------------------------------ channels
@app.put("/api/channels/{cid}")
def put_channel(cid: str, data: dict = Body(...)):
    data["id"] = cid
    save_channel(data)
    return {"ok": True}


# -------------------------------------------------------------- marketing tools
def _wrap(fn):
    try:
        return fn()
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}")


@app.get("/api/tools/suggest")
def tool_suggest(q: str, lang: str = "vi", expand: bool = False):
    return _wrap(lambda: youtube.suggest_expand(q, lang) if expand else {q: youtube.suggest(q, lang)})


@app.get("/api/tools/channels")
def tool_channels():
    ch = load_channels()
    return _wrap(lambda: youtube.channel_stats([c.get("youtube_channel_id", "") for c in ch.values()]))


@app.get("/api/tools/competitors/{cid}")
def tool_competitors(cid: str):
    ch = load_channels()[cid]
    return _wrap(lambda: youtube.latest_videos(ch.get("competitors", [])))


@app.get("/api/tools/search")
def tool_search(q: str, lang: str = "vi", days: int = 30):
    return _wrap(lambda: youtube.search_outliers(q, lang, days))


class Idea(BaseModel):
    title_vi: str
    title_en: str
    hook: str
    tropes: List[str]
    why_it_works: str


class Ideas(BaseModel):
    items: List[Idea]


class IdeaReq(BaseModel):
    context: str = ""
    count: int = 6


@app.post("/api/tools/ideas")
def tool_ideas(r: IdeaReq):
    from studio.prompts import SHOWRUNNER
    lib = story.trope_library()
    user = (f"Pitch {r.count} ORIGINAL series ideas for our two channels. Trope library: "
            f"{json.dumps(lib['tropes'], ensure_ascii=False)}\nMarket signals / creator notes: {r.context or '(none)'}\n"
            "hook and why_it_works in Vietnamese. Each idea must twist at least one trope in a fresh way.")
    return _wrap(lambda: generate(Ideas, SHOWRUNNER, user, effort="medium", log=lambda *_: None).model_dump())


class TitleReq(BaseModel):
    topic: str
    lang: str = "vi"


class Titles(BaseModel):
    titles: List[str]
    thumbnail_texts: List[str]


@app.post("/api/tools/titles")
def tool_titles(r: TitleReq):
    from studio.prompts import MARKETER
    user = f"Language: {'Vietnamese' if r.lang == 'vi' else 'English'}\nVideo topic: {r.topic}\n" \
           "Give 10 title options (<=70 chars) and 6 thumbnail texts (2-5 words)."
    return _wrap(lambda: generate(Titles, MARKETER, user, effort="low", log=lambda *_: None).model_dump())


class VoiceReq(BaseModel):
    lang: str = "vi"
    text: str


@app.post("/api/tools/voice-preview")
def voice_preview(r: VoiceReq):
    out = PREVIEW / f"preview_{r.lang}_{int(time.time())}.wav"
    _wrap(lambda: tts.synth(r.text[:500], r.lang, out))
    return FileResponse(out, media_type="audio/wav")


# ------------------------------------------------------------------ calendar
@app.get("/api/calendar")
def get_calendar():
    return json.loads(CAL.read_text("utf-8")) if CAL.exists() else []


@app.put("/api/calendar")
def put_calendar(items: list = Body(...)):
    CAL.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf-8")
    return {"ok": True}
