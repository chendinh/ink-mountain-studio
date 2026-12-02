"""Upload sheet: final description with chapter timestamps, tags, checklist."""
from __future__ import annotations

from . import store
from .config import channel_for_lang
from .render import scene_start_times


def _ts(t: float) -> str:
    t = int(t); h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


CHECKLIST = {
    "vi": [
        "Xem lại toàn bộ video 1 lượt (ảnh lỗi tay/mặt, phát âm tên nhân vật)",
        "Chọn 1 tiêu đề + 1 thumbnail; bật 'Test & Compare' với 2 thumbnail còn lại",
        "Altered/synthetic content: chọn 'Không' cho nội dung hoạt hình/kỳ ảo rõ ràng",
        "Thêm vào playlist của series, bật end screen trỏ tới tập tiếp theo",
        "Ghim bình luận, đăng community post sau 1 giờ",
        "Cắt 3 Shorts từ tập này và lên lịch trong 3 ngày sau",
    ],
    "en": [
        "Watch the full render once (broken hands/faces, name pronunciation)",
        "Pick 1 title + 1 thumbnail; run 'Test & Compare' with the other 2 thumbnails",
        "Upload the .srt as English CC so YouTube can auto-translate it",
        "Add to the series playlist; end screen → next episode",
        "Pin the comment; publish the community post 1 hour later",
        "Cut 3 Shorts and schedule them over the next 3 days",
    ],
}


def upload_sheet(slug: str, ep: int, lang: str) -> dict:
    pack = store.load_marketing(slug, ep, lang)
    if not pack:
        raise RuntimeError("Chưa có marketing pack")
    ch = channel_for_lang(lang)
    try:
        starts = scene_start_times(slug, ep, lang)
        rows, last = [], -999.0
        for i, c in enumerate(sorted(pack.chapters, key=lambda c: c.scene_no)):
            t = 0.0 if i == 0 else starts.get(c.scene_no, 0.0)
            if t - last >= 10:  # YouTube: first chapter 0:00, each chapter >= 10s, at least 3
                rows.append(f"{_ts(t)} {c.label}"); last = t
        chapters = "\n".join(rows) if len(rows) >= 3 else ""
    except FileNotFoundError:
        chapters = "(render voice first to compute timestamps)"
    footer = ch.get("description_footer", "").strip()
    tags = " ".join(h for h in pack.hashtags if h not in footer)
    chap = f"{'Chương' if lang == 'vi' else 'Chapters'}:\n{chapters}\n\n" if chapters else ""
    desc = f"{pack.description.strip()}\n\n{chap}{footer}\n\n{tags}".strip()
    sheet = {"titles": pack.titles, "description": desc, "tags": ", ".join(pack.tags),
             "pinned_comment": pack.pinned_comment, "community_post": pack.community_post,
             "shorts": [s.model_dump() for s in pack.shorts], "checklist": CHECKLIST[lang]}
    out = store.ep_dir(slug, ep) / "output" / f"upload_{lang}.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        "TITLES:\n" + "\n".join(f"- {t}" for t in pack.titles) + f"\n\nDESCRIPTION:\n{desc}\n\nTAGS:\n{sheet['tags']}"
        f"\n\nPINNED COMMENT:\n{pack.pinned_comment}\n\nCOMMUNITY POST:\n{pack.community_post}\n", "utf-8")
    return sheet
