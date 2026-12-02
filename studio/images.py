"""Scene image generation with character-consistency references.

Providers:
  gemini      – Google Gemini image model; accepts reference images → best character consistency.
  openai      – gpt-image; uses /images/edits with reference images when available.
  placeholder – offline gradient cards, for testing the pipeline for free.
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from . import store
from .config import setting
from .schemas import Scene, SeriesBible

SHOT_HINT = {
    "establishing": "wide establishing shot, vast scale, small figures",
    "wide": "wide shot, full bodies visible",
    "medium": "medium shot, waist up",
    "closeup": "close-up on face, intense emotion, shallow depth of field",
    "extreme_closeup": "extreme close-up on eyes, dramatic",
    "action": "dynamic action shot, motion lines, energy effects, dutch angle",
    "pov": "first-person point of view",
    "insert": "detailed insert shot of an object",
}


# ------------------------------------------------------------------ prompts
def build_prompt(bible: SeriesBible, scene: Scene) -> str:
    chars = {c.id: c for c in bible.characters}
    locs = {l.id: l for l in bible.locations}
    parts = [bible.art_style, SHOT_HINT.get(scene.shot, ""), scene.image_prompt]
    for cid in scene.characters[:3]:
        if cid in chars:
            parts.append(f"{chars[cid].name_en}: {chars[cid].visual_dna}")
    if scene.location in locs:
        parts.append(f"Setting: {locs[scene.location].visual}")
    parts.append(f"Mood: {scene.mood}. Horizontal 16:9 cinematic frame. No text, no letters, no watermark.")
    parts.append(f"Avoid: {bible.negative_prompt}")
    return "\n".join(p for p in parts if p)


def character_sheet_prompt(bible: SeriesBible, cid: str) -> str:
    c = next(c for c in bible.characters if c.id == cid)
    return (f"{bible.art_style}\nCharacter reference sheet of {c.name_en}: {c.visual_dna}. "
            "Front view full body and a face close-up side by side, neutral pose, plain light grey background, "
            "consistent design, no text.")


# ---------------------------------------------------------------- providers
def _gemini(prompt: str, refs: list[Path], aspect: str) -> bytes:
    key = os.environ["GEMINI_API_KEY"]
    parts = [{"text": prompt}]
    for r in refs:
        parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(r.read_bytes()).decode()}})
    if refs:
        parts[0]["text"] = ("Keep the characters' faces, hair, outfits and colours EXACTLY as in the reference "
                            "images.\n" + prompt)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{setting('GEMINI_IMAGE_MODEL')}:generateContent"
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}}
    r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
    r.raise_for_status()
    for cand in r.json().get("candidates", []):
        for p in cand.get("content", {}).get("parts", []):
            data = p.get("inlineData") or p.get("inline_data")
            if data:
                return base64.b64decode(data["data"])
    raise RuntimeError(f"Gemini returned no image: {r.text[:300]}")


def _openai(prompt: str, refs: list[Path], aspect: str) -> bytes:
    key = os.environ["OPENAI_API_KEY"]
    size = {"16:9": "1536x1024", "9:16": "1024x1536", "1:1": "1024x1024"}[aspect]
    headers = {"Authorization": f"Bearer {key}"}
    if refs:
        files = [("image[]", (r.name, r.read_bytes(), "image/png")) for r in refs]
        data = {"model": setting("OPENAI_IMAGE_MODEL"), "prompt": prompt, "size": size, "quality": "medium"}
        r = requests.post("https://api.openai.com/v1/images/edits", headers=headers, data=data, files=files,
                          timeout=300)
    else:
        r = requests.post("https://api.openai.com/v1/images/generations", headers=headers, timeout=300,
                          json={"model": setting("OPENAI_IMAGE_MODEL"), "prompt": prompt, "size": size, "quality": "medium"})
    r.raise_for_status()
    return base64.b64decode(r.json()["data"][0]["b64_json"])


def _placeholder(prompt: str, refs: list[Path], aspect: str) -> bytes:
    w, h = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}[aspect]
    hsh = hashlib.md5(prompt.encode()).digest()
    c1, c2 = (hsh[0] // 2, hsh[1] // 3, 60 + hsh[2] // 3), (hsh[3] // 4, 20 + hsh[4] // 4, 30 + hsh[5] // 5)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    for i in range(0, w, 160):  # mountains so motion is visible
        d.polygon([(i - 200, h), (i + 80, h * 0.45 + (hsh[i % 16] % 120)), (i + 360, h)], fill=(20, 24, 40))
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 34)
    except OSError:
        font = ImageFont.load_default()
    text = prompt.split("\n")[2][:260] if prompt.count("\n") >= 2 else prompt[:260]
    words, line, y = text.split(), "", 80
    for wd in words:
        if len(line) + len(wd) > 60:
            d.text((80, y), line, fill=(235, 225, 200), font=font); y += 46; line = ""
        line += wd + " "
    d.text((80, y), line, fill=(235, 225, 200), font=font)
    buf = io.BytesIO(); img.save(buf, "PNG")
    return buf.getvalue()


PROVIDERS = {"gemini": _gemini, "openai": _openai, "placeholder": _placeholder}


def _render(prompt: str, refs: list[Path], out: Path, aspect: str = "16:9", provider: str | None = None) -> None:
    fn = PROVIDERS[provider or setting("IMAGE_PROVIDER")]
    raw = fn(prompt, refs, aspect)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.open(io.BytesIO(raw)).convert("RGB").save(out, "PNG")


# ------------------------------------------------------------------- public
def char_ref_path(slug: str, cid: str) -> Path:
    return store.series_dir(slug) / "characters" / f"{cid}.png"


def make_character_refs(slug: str, force: bool = False, log=print) -> None:
    bible = store.load_bible(slug)
    for c in bible.characters:
        p = char_ref_path(slug, c.id)
        if p.exists() and not force:
            continue
        log(f"[image] character sheet {c.id}")
        _render(character_sheet_prompt(bible, c.id), [], p, "16:9")


def scene_image_path(slug: str, ep: int, no: int) -> Path:
    return store.ep_dir(slug, ep) / "images" / f"s{no:03d}.png"


def make_scene_images(slug: str, ep: int, only: list[int] | None = None, force: bool = False,
                      workers: int = 4, log=print) -> None:
    bible = store.load_bible(slug)
    script = store.load_script(slug, ep)
    if setting("IMAGE_PROVIDER") != "placeholder":
        make_character_refs(slug, log=log)
    store.set_step(slug, ep, "images", "running")
    todo = [s for s in script.scenes if (only is None or s.no in only)
            and (force or not scene_image_path(slug, ep, s.no).exists())]
    log(f"[image] {len(todo)} scenes to render with provider={setting('IMAGE_PROVIDER')}")

    def job(s: Scene):
        refs = [char_ref_path(slug, c) for c in s.characters[:3] if char_ref_path(slug, c).exists()]
        _render(build_prompt(bible, s), refs, scene_image_path(slug, ep, s.no))
        return s.no

    errors = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(job, s): s.no for s in todo}
        for f in as_completed(futs):
            try:
                log(f"[image] scene {f.result()} ✓")
            except Exception as e:  # keep going; failed scenes can be retried individually
                errors += 1
                log(f"[image] scene {futs[f]} ✗ {e}")
    store.set_step(slug, ep, "images", "error" if errors else "done")
    if errors:
        raise RuntimeError(f"{errors} ảnh lỗi – chạy lại bước ảnh để thử lại các cảnh thiếu")
