"""Command line: python -m studio.cli <command> ...

  series   --genre "tu tiên" --tropes "phe-vat,trung-sinh" --brief "..."   create a series bible (Claude API)
  episode  <slug> <ep> [--minutes 15]                                      write an episode script (Claude API)
  images   <slug> <ep> [--scenes 3,7] [--force]                            generate scene images
  voice    <slug> <ep> <vi|en>                                             narration
  render   <slug> <ep> <vi|en> [--scenes 1-10] [--vertical]               build the video
  marketing <slug> <ep> <vi|en>                                            titles/description/tags/thumbnails
  shorts   <slug> <ep> <vi|en>                                             render the 3 planned Shorts
  produce  <slug> <ep> [--minutes 15]                                      everything above, both channels
  sheet    <slug> <ep> <vi|en>                                             print the upload sheet
"""
from __future__ import annotations

import argparse
import json

from . import images, pipeline, publish, render, store, story, thumbnail, tts
from .awake import keep_awake


def _range(s: str | None):
    if not s:
        return None
    a, b = s.split("-")
    return int(a), int(b)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("series"); p.add_argument("--genre", default="tu tiên"); p.add_argument("--tropes", default="")
    p.add_argument("--brief", default=""); p.add_argument("--inspirations", default=""); p.add_argument("--arcs", type=int, default=4)
    for name in ("episode", "images", "produce"):
        p = sub.add_parser(name); p.add_argument("slug"); p.add_argument("ep", type=int)
        p.add_argument("--minutes", type=int, default=15); p.add_argument("--direction", default="")
        p.add_argument("--scenes", default=None); p.add_argument("--force", action="store_true")
    for name in ("voice", "render", "marketing", "shorts", "sheet"):
        p = sub.add_parser(name); p.add_argument("slug"); p.add_argument("ep", type=int); p.add_argument("lang", choices=["vi", "en"])
        p.add_argument("--scenes", default=None); p.add_argument("--vertical", action="store_true"); p.add_argument("--force", action="store_true")
    a = ap.parse_args()
    with keep_awake():
        run(a)


def run(a):
    if a.cmd == "series":
        print(story.create_series(a.brief, a.genre, [t for t in a.tropes.split(",") if t], a.inspirations, a.arcs))
    elif a.cmd == "episode":
        story.create_episode(a.slug, a.ep, a.minutes, a.direction)
    elif a.cmd == "images":
        only = [int(x) for x in a.scenes.split(",")] if a.scenes else None
        images.make_scene_images(a.slug, a.ep, only=only, force=a.force)
    elif a.cmd == "voice":
        tts.make_voice(a.slug, a.ep, a.lang, force=a.force)
    elif a.cmd == "render":
        render.render(a.slug, a.ep, a.lang, scenes=_range(a.scenes), vertical=a.vertical)
    elif a.cmd == "marketing":
        story.create_marketing(a.slug, a.ep, a.lang)
        thumbnail.make_episode_thumbnails(a.slug, a.ep, a.lang)
    elif a.cmd == "shorts":
        pipeline.render_shorts(a.slug, a.ep, a.lang)
    elif a.cmd == "produce":
        pipeline.produce(a.slug, a.ep, minutes=a.minutes, direction=a.direction)
    elif a.cmd == "sheet":
        print(json.dumps(publish.upload_sheet(a.slug, a.ep, a.lang), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
