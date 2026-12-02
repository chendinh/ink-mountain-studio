"""1280x720 thumbnails: scene art + darkened edge + huge outlined text."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import store
from .config import ASSETS
from .images import scene_image_path

FONT_CANDIDATES = [
    *(sorted((ASSETS / "fonts").glob("*.ttf")) if (ASSETS / "fonts").exists() else []),
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    Path("/Library/Fonts/Arial Bold.ttf"),
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(str(f), size)
    return ImageFont.load_default()


def _wrap(text: str, font, max_w: int, draw) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            lines.append(cur); cur = w
    return lines + [cur] if cur else lines


def make_thumbnail(src: Path, text: str, out: Path, accent=(255, 210, 40), side: str = "left") -> Path:
    W, H = 1280, 720
    im = Image.open(src).convert("RGB")
    scale = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    im = im.crop(((im.width - W) // 2, (im.height - H) // 2, (im.width - W) // 2 + W, (im.height - H) // 2 + H))
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.25)).enhance(1.12)
    # darken the text side so words pop on a phone screen
    shade = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shade)
    for x in range(W):
        t = (1 - x / (W * 0.65)) if side == "left" else ((x - W * 0.35) / (W * 0.65))
        sd.line([(x, 0), (x, H)], fill=int(max(0, min(1, t)) * 190))
    im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, shade.filter(ImageFilter.GaussianBlur(30)))
    d = ImageDraw.Draw(im)
    size = 128
    while size > 60:
        font = _font(size)
        lines = _wrap(text.upper(), font, int(W * 0.55), d)
        if len(lines) <= 3:
            break
        size -= 8
    y = H // 2 - len(lines) * size * 0.55
    for i, line in enumerate(lines):
        x = 50 if side == "left" else W - 50 - d.textlength(line, font=font)
        fill = accent if i == len(lines) - 1 else (255, 255, 255)
        d.text((x, y), line, font=font, fill=fill, stroke_width=max(6, size // 14), stroke_fill=(0, 0, 0))
        y += size * 1.08
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=92)
    return out


def make_episode_thumbnails(slug: str, ep: int, lang: str, log=print) -> list[Path]:
    pack = store.load_marketing(slug, ep, lang)
    if not pack:
        raise RuntimeError("Chưa có marketing pack – chạy bước marketing trước")
    src = store.ep_dir(slug, ep) / "images" / "thumb_base.png"
    if not src.exists():
        src = scene_image_path(slug, ep, pack.thumbnail_scene)
    outs = []
    for i, text in enumerate(pack.thumbnail_text[:3], 1):
        out = store.ep_dir(slug, ep) / "output" / f"thumb_{lang}_{i}.jpg"
        make_thumbnail(src, text, out, side="left" if i % 2 else "right")
        outs.append(out)
        log(f"[thumb:{lang}] {out.name}: {text}")
    store.set_step(slug, ep, "thumbnail", "done", lang)
    return outs


def make_thumb_base(slug: str, ep: int, lang: str = "en", log=print) -> None:
    """Optional: render a dedicated dramatic image for the thumbnail from the marketing prompt."""
    from .images import _render, char_ref_path
    bible = store.load_bible(slug)
    pack = store.load_marketing(slug, ep, lang)
    mc = bible.characters[0]
    refs = [char_ref_path(slug, mc.id)] if char_ref_path(slug, mc.id).exists() else []
    prompt = (f"{bible.art_style}\nYouTube thumbnail art, extreme emotion, high contrast, subject on one side, "
              f"simple background on the other side.\n{pack.thumbnail_prompt}\n{mc.name_en}: {mc.visual_dna}\n"
              f"No text. Avoid: {bible.negative_prompt}")
    _render(prompt, refs, store.ep_dir(slug, ep) / "images" / "thumb_base.png")
    log("[thumb] dedicated thumbnail art ✓")
