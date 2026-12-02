"""Female narration per scene. edge-tts (free) or ElevenLabs (premium)."""
from __future__ import annotations

import asyncio
import os
import subprocess
import wave
from pathlib import Path

import requests

from . import store
from .config import TTS_PROVIDER, channel_for_lang
from .ffmpeg import FFMPEG


def audio_dir(slug: str, ep: int, lang: str) -> Path:
    return store.ep_dir(slug, ep) / "audio" / lang


def wav_duration(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


async def _edge(text: str, voice: str, rate: str, pitch: str, out: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def _elevenlabs(text: str, voice_id: str, out: Path) -> None:
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
        json={"text": text, "model_id": os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2"),
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.35}},
        timeout=120,
    )
    r.raise_for_status()
    out.write_bytes(r.content)


def synth(text: str, lang: str, out_wav: Path) -> float:
    ch = channel_for_lang(lang)
    v = ch["voice"]
    mp3 = out_wav.with_suffix(".mp3")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    provider = v.get("provider", TTS_PROVIDER)
    if provider == "elevenlabs" and v.get("elevenlabs_voice_id") and os.getenv("ELEVENLABS_API_KEY"):
        _elevenlabs(text, v["elevenlabs_voice_id"], mp3)
    else:
        asyncio.run(_edge(text, v["edge_voice"], v.get("rate", "+0%"), v.get("pitch", "+0Hz"), mp3))
    # normalise to 48k stereo wav, light compression + EQ for a clearer, warmer narrator
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(mp3), "-af",
                    "highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,"
                    "equalizer=f=3000:t=q:w=1:g=2",
                    "-ar", "48000", "-ac", "2", str(out_wav)], check=True)
    mp3.unlink(missing_ok=True)
    return wav_duration(out_wav)


def make_voice(slug: str, ep: int, lang: str, force: bool = False, workers: int = 4, log=print) -> None:
    from concurrent.futures import ThreadPoolExecutor

    script = store.load_script(slug, ep)
    store.set_step(slug, ep, "voice", "running", lang)
    d = audio_dir(slug, ep, lang)

    def job(s) -> float:
        out = d / f"s{s.no:03d}.wav"
        if out.exists() and not force:
            return wav_duration(out)
        text = s.narration_vi if lang == "vi" else s.narration_en
        for attempt in range(3):
            try:
                dur = synth(text, lang, out)
                log(f"[voice:{lang}] scene {s.no} ✓")
                return dur
            except Exception as e:
                log(f"[voice:{lang}] scene {s.no} attempt {attempt + 1} failed: {e}")
        raise RuntimeError(f"Không tạo được giọng đọc cảnh {s.no}")

    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            total = sum(pool.map(job, script.scenes))
    except Exception:
        store.set_step(slug, ep, "voice", "error", lang)
        raise
    store.set_step(slug, ep, "voice", "done", lang)
    log(f"[voice:{lang}] total narration {total / 60:.1f} min")
