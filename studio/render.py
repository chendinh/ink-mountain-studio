"""Video assembly: Ken Burns motion per image, crossfades, subtitles, music ducking, loudness.

Why the motion matters: YouTube flags uploads that are a single still image (or near-static slides) as
low-effort / "static image" content. Every frame here moves: eased camera zoom/pan rendered on a
super-sampled image (no jitter), film grain that changes per frame, vignette, and crossfade transitions.
"""
from __future__ import annotations

import random
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from . import store
from .config import ASSETS, channel_for_lang
from .ffmpeg import FFMPEG
from .images import scene_image_path
from .schemas import Scene
from .tts import audio_dir, wav_duration

FPS = 30
XFADE = 0.6      # crossfade length (s)
LEAD = 0.25      # silence before narration starts in a scene
GAP = 0.45       # breathing room after narration
TAIL = 2.0       # extra hold on the very last scene
CHUNK = 12       # clips per xfade graph (keeps ffmpeg graphs small)


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(cmd[:8])} …\n{p.stderr[-1500:]}")


@dataclass
class Shot:
    scene: Scene
    image: Path
    audio: Path
    audio_len: float
    duration: float  # clip length incl. the overlap with the next clip


# ------------------------------------------------------------- motion clip
def _motion_exprs(motion: str, n_frames: int, rng: random.Random) -> tuple[str, str, str]:
    if motion == "auto":
        motion = rng.choice(["zoom_in", "zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up"])
    p = f"(on/{max(n_frames - 1, 1)})"
    amt = rng.uniform(0.10, 0.16)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "zoom_in":
        return f"1+{amt:.3f}*{p}", cx, cy
    if motion == "zoom_out":
        return f"{1 + amt:.3f}-{amt:.3f}*{p}", cx, cy
    z = f"1.14+0.03*{p}"  # pans keep a slight push-in for parallax feel
    if motion == "pan_right":
        return z, f"(iw-iw/zoom)*{p}", cy
    if motion == "pan_left":
        return z, f"(iw-iw/zoom)*(1-{p})", cy
    if motion == "pan_down":
        return z, cx, f"(ih-ih/zoom)*{p}"
    return z, cx, f"(ih-ih/zoom)*(1-{p})"  # pan_up


def _prep_image(src: Path, dst: Path, w: int, h: int, ss: int) -> None:
    """Cover-crop to the output aspect and supersample so zoompan's integer rounding is invisible."""
    im = Image.open(src).convert("RGB")
    tw, th = w * ss, h * ss
    scale = max(tw / im.width, th / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    left, top = (im.width - tw) // 2, (im.height - th) // 2
    im.crop((left, top, left + tw, top + th)).save(dst, "PNG")


def render_clip(shot: Shot, out: Path, w: int, h: int, ss: int, seed: int) -> None:
    rng = random.Random(seed)
    prepped = out.with_suffix(".src.png")
    _prep_image(shot.image, prepped, w, h, ss)
    n = round(shot.duration * FPS)
    z, x, y = _motion_exprs(shot.scene.motion, n, rng)
    vf = (f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps={FPS},"
          f"vignette=angle=PI/5,format=yuv420p")
    tmp = out.with_name(out.stem + ".tmp.mp4")  # atomic: a killed render never leaves a broken cached clip
    run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(prepped),
         "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-pix_fmt", "yuv420p", str(tmp)])
    tmp.rename(out)
    prepped.unlink(missing_ok=True)


# ------------------------------------------------------------------ joining
def _transition(prev: Scene, nxt: Scene) -> str:
    if nxt.shot == "establishing" or (prev.mood != nxt.mood and nxt.mood in {"sad", "horror", "mysterious"}):
        return "fadeblack"
    if nxt.shot == "action":
        return "zoomin"
    return "fade"


def xfade_join(clips: list[Path], durs: list[float], trans: list[str], out: Path) -> float:
    """Chain xfade over clips. trans[k] is the transition into clip k+1. Returns output duration."""
    if len(clips) == 1:
        run([FFMPEG, "-y", "-loglevel", "error", "-i", str(clips[0]), "-c", "copy", str(out)])
        return durs[0]
    inputs, fc, last, length = [], [], "[0:v]", durs[0]
    for c in clips:
        inputs += ["-i", str(c)]
    for k in range(1, len(clips)):
        off = length - XFADE
        tag = f"[v{k}]"
        fc.append(f"{last}[{k}:v]xfade=transition={trans[k - 1]}:duration={XFADE}:offset={off:.3f}{tag}")
        last, length = tag, length + durs[k] - XFADE
    run([FFMPEG, "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc), "-map", last,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)])
    return length


# ---------------------------------------------------------------- audio
def build_narration(shots: list[Shot], out: Path) -> None:
    segs, listfile = [], out.with_suffix(".txt")
    for i, s in enumerate(shots):
        seg_len = s.duration if i == len(shots) - 1 else s.duration - XFADE
        seg = out.parent / f"nar_{i:03d}.wav"
        run([FFMPEG, "-y", "-loglevel", "error", "-i", str(s.audio), "-af",
             f"adelay={int(LEAD * 1000)}:all=1,apad=whole_dur={seg_len:.3f}", "-t", f"{seg_len:.3f}",
             "-ar", "48000", "-ac", "2", str(seg)])
        segs.append(seg)
    listfile.write_text("".join(f"file '{p.name}'\n" for p in segs))
    run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy",
         str(out)])
    for p in segs:
        p.unlink()
    listfile.unlink()


def pick_music(mood_hint: str = "") -> Path | None:
    d = ASSETS / "music"
    if not d.exists():
        return None
    pool = list((d / mood_hint).glob("*.mp3")) if mood_hint and (d / mood_hint).exists() else []
    pool = pool or list(d.glob("*.mp3")) + list(d.glob("*/*.mp3"))
    return random.choice(pool) if pool else None


# ------------------------------------------------------------- subtitles
def _fmt_srt(t: float) -> str:
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass(t: float) -> str:
    cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _chunks(text: str, max_len: int) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]
    out = []
    for s in sentences:
        n = -(-len(s) // max_len)  # pieces needed; split into balanced pieces, preferring commas
        while n > 1:
            target = len(s) // n
            spaces = [i for i, c in enumerate(s) if c == " "]
            if not spaces:
                break
            cut = min(spaces, key=lambda i: abs(i - target) - (8 if s[i - 1] == "," else 0))
            out.append(s[:cut].strip()); s = s[cut:].strip(); n -= 1
        if s:
            out.append(s)
    return out


def build_subtitles(shots: list[Shot], lang: str, srt: Path, ass: Path, vertical: bool) -> None:
    cues, t = [], 0.0
    max_len = 38 if vertical else 80
    for s in shots:
        text = s.scene.narration_vi if lang == "vi" else s.scene.narration_en
        parts = _chunks(text, max_len)
        total = sum(len(p) for p in parts) or 1
        cur = t + LEAD
        for p in parts:
            d = s.audio_len * len(p) / total
            cues.append((cur, cur + d, p)); cur += d
        t += s.duration - XFADE
    srt.write_text("".join(f"{i}\n{_fmt_srt(a)} --> {_fmt_srt(b)}\n{tx}\n\n"
                           for i, (a, b, tx) in enumerate(cues, 1)), "utf-8")
    w, h = (1080, 1920) if vertical else (1920, 1080)
    size, margin = (64, 520) if vertical else (54, 70)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},&H00FFFFFF,&H000000FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass.write_text(header + "".join(f"Dialogue: 0,{_fmt_ass(a)},{_fmt_ass(b)},Default,,0,0,0,,{tx}\n"
                                    for a, b, tx in cues), "utf-8")


# -------------------------------------------------------------------- main
def render(slug: str, ep: int, lang: str, scenes: tuple[int, int] | None = None, vertical: bool = False,
           out_name: str | None = None, supersample: int = 2, workers: int = 3, log=print) -> Path:
    ch = channel_for_lang(lang)
    script = store.load_script(slug, ep)
    edir = store.ep_dir(slug, ep)
    work = edir / "work" / (f"{lang}_v" if vertical else lang)
    work.mkdir(parents=True, exist_ok=True)
    out_dir = edir / "output"; out_dir.mkdir(exist_ok=True)
    out = out_dir / (out_name or (f"short_{lang}.mp4" if vertical else f"{lang}.mp4"))
    w, h = (1080, 1920) if vertical else (1920, 1080)

    sel = [s for s in script.scenes if not scenes or scenes[0] <= s.no <= scenes[1]]
    shots = []
    for i, s in enumerate(sel):
        img, aud = scene_image_path(slug, ep, s.no), audio_dir(slug, ep, lang) / f"s{s.no:03d}.wav"
        if not img.exists() or not aud.exists():
            raise FileNotFoundError(f"Thiếu ảnh hoặc giọng đọc cho cảnh {s.no} ({img.name}/{aud.name})")
        a = wav_duration(aud)
        dur = LEAD + a + GAP + (XFADE if i < len(sel) - 1 else TAIL)
        shots.append(Shot(s, img, aud, a, dur))
    if not scenes:
        store.set_step(slug, ep, "render", "running", lang)
    log(f"[render:{lang}] {len(shots)} scenes, {w}x{h}, ~{sum(s.duration - XFADE for s in shots) / 60:.1f} min")

    # 1. motion clips (parallel, cached by duration+image mtime)
    def clip_job(i_shot):
        i, sh = i_shot
        key = f"{sh.duration:.3f}_{int(sh.image.stat().st_mtime)}"
        c = work / f"c{sh.scene.no:03d}_{key}.mp4"
        if not c.exists():
            for old in work.glob(f"c{sh.scene.no:03d}_*.mp4"):
                old.unlink()
            render_clip(sh, c, w, h, supersample, seed=hash((slug, ep, sh.scene.no)) & 0xFFFF)
        return c

    with ThreadPoolExecutor(max_workers=workers) as pool:
        clips = []
        for i, c in enumerate(pool.map(clip_job, enumerate(shots))):
            clips.append(c)
            if (i + 1) % 10 == 0 or i == len(shots) - 1:
                log(f"[render:{lang}] motion clips {i + 1}/{len(shots)}")

    # 2. crossfade join, in chunks then chunks together
    trans = [_transition(shots[k].scene, shots[k + 1].scene) for k in range(len(shots) - 1)]
    durs = [s.duration for s in shots]
    parts, part_durs, part_trans = [], [], []
    for start in range(0, len(clips), CHUNK):
        end = min(start + CHUNK, len(clips))
        p = work / f"part{start // CHUNK:03d}.mp4"
        part_durs.append(xfade_join(clips[start:end], durs[start:end], trans[start:end - 1], p))
        parts.append(p)
        if end < len(clips):
            part_trans.append(trans[end - 1])
    video = work / "video.mp4"
    xfade_join(parts, part_durs, part_trans, video)
    log(f"[render:{lang}] transitions joined")

    # 3. narration, subtitles, music, final mux
    narration = work / "narration.wav"
    build_narration(shots, narration)
    srt, ass = out.with_suffix(".srt"), work / "subs.ass"
    build_subtitles(shots, lang, srt, ass, vertical)

    vf = []
    if ch.get("grain", 0):  # light film grain, applied once at the end (it inflates bitrate, keep it subtle)
        vf.append(f"noise=alls={int(ch['grain'])}:allf=t")
    if ch.get("burn_subtitles", True) or vertical:
        vf.append("ass=subs.ass:fontsdir=/System/Library/Fonts/Supplemental")
    logo = ASSETS / f"logo_{ch['id']}.png"
    inputs = ["-i", "video.mp4", "-i", "narration.wav"]
    music = pick_music(sel[0].mood)
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
    if logo.exists():
        inputs += ["-i", str(logo)]
    fc = [f"[0:v]{','.join(vf) or 'null'}[vs]"]
    vlabel = "[vs]"
    if logo.exists():
        li = 3 if music else 2
        fc.append(f"[{li}:v]scale=-1:{h // 14},format=rgba,colorchannelmixer=aa=0.55[lg]")
        fc.append(f"[vs][lg]overlay=W-w-40:40[vo]")
        vlabel = "[vo]"
    total = sum(s.duration for s in shots) - XFADE * (len(shots) - 1)
    if music:
        fc.append(f"[2:a]volume={ch.get('music_volume', 0.18)},afade=t=in:d=2,"
                  f"afade=t=out:st={max(total - 3, 0):.2f}:d=3[m]")
        fc.append("[1:a]asplit=2[n1][n2]")
        fc.append("[m][n2]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[md]")
        fc.append("[n1][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        fc.append("[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    cmd = [FFMPEG, "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc),
           "-map", vlabel, "-map", "[a]", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out.resolve())]
    p = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
    if p.returncode != 0:
        if not scenes:
            store.set_step(slug, ep, "render", "error", lang)
        raise RuntimeError(p.stderr[-1500:])
    for f in parts + [video, narration]:
        f.unlink(missing_ok=True)
    if not scenes:
        store.set_step(slug, ep, "render", "done", lang)
    log(f"[render:{lang}] ✓ {out.relative_to(store.series_dir(slug).parent.parent)} ({total / 60:.1f} min)")
    return out


def scene_start_times(slug: str, ep: int, lang: str) -> dict[int, float]:
    """Start time of each scene in the full render – used to turn marketing chapters into timestamps."""
    script = store.load_script(slug, ep)
    t, out = 0.0, {}
    n = len(script.scenes)
    for i, s in enumerate(script.scenes):
        out[s.no] = t
        a = wav_duration(audio_dir(slug, ep, lang) / f"s{s.no:03d}.wav")
        t += LEAD + a + GAP + (XFADE if i < n - 1 else TAIL) - XFADE
    return out
