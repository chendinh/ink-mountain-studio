"""One-call production of an episode for both channels."""
from __future__ import annotations

from . import images, render, store, story, thumbnail, tts
from .config import LANGS


def produce(slug: str, ep: int, langs: tuple[str, ...] = LANGS, minutes: int = 15, direction: str = "",
            with_marketing: bool = True, log=print) -> None:
    if ep not in store.list_episodes(slug):
        story.create_episode(slug, ep, minutes=minutes, direction=direction, log=log)
    images.make_scene_images(slug, ep, log=log)
    for lang in langs:
        tts.make_voice(slug, ep, lang, log=log)
        render.render(slug, ep, lang, log=log)
        if with_marketing:
            story.create_marketing(slug, ep, lang, log=log)
            thumbnail.make_episode_thumbnails(slug, ep, lang, log=log)
    log(f"[pipeline] ep{ep:03d} hoàn tất ✓")


def render_shorts(slug: str, ep: int, lang: str, log=print) -> None:
    pack = store.load_marketing(slug, ep, lang)
    if not pack:
        raise RuntimeError("Chưa có marketing pack (chứa kế hoạch Shorts)")
    tts.make_voice(slug, ep, lang, log=log)
    for i, s in enumerate(pack.shorts, 1):
        render.render(slug, ep, lang, scenes=(s.scene_from, s.scene_to), vertical=True,
                      out_name=f"short_{lang}_{i}.mp4", log=log)
