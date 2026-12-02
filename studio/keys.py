"""API key management for the Settings page: status (masked), save to .env, and free connection tests."""
from __future__ import annotations

import os

import requests

from .config import DEFAULTS, save_env, setting

SERVICES = [
    {"key": "GEMINI_API_KEY", "name": "Google Gemini", "level": "required",
     "purpose": "Tạo ảnh phân cảnh, ảnh tham chiếu nhân vật, ảnh thumbnail.",
     "url": "https://aistudio.google.com/apikey", "model_setting": "GEMINI_IMAGE_MODEL"},
    {"key": "ANTHROPIC_API_KEY", "name": "Anthropic Claude", "level": "required",
     "purpose": "Tạo series, viết kịch bản, SEO ngay trong app. Không có key vẫn viết được qua Claude Code.",
     "url": "https://console.anthropic.com/settings/keys", "model_setting": "CLAUDE_MODEL"},
    {"key": "YOUTUBE_API_KEY", "name": "YouTube Data API v3", "level": "recommended",
     "purpose": "Số liệu kênh, theo dõi đối thủ, tìm video nổi. Miễn phí 10.000 đơn vị/ngày.",
     "url": "https://console.cloud.google.com/apis/library/youtube.googleapis.com", "model_setting": None},
    {"key": "OPENAI_API_KEY", "name": "OpenAI", "level": "optional",
     "purpose": "Ảnh dự phòng khi Gemini lỗi hoặc vẽ sai một cảnh khó.",
     "url": "https://platform.openai.com/api-keys", "model_setting": "OPENAI_IMAGE_MODEL"},
    {"key": "ELEVENLABS_API_KEY", "name": "ElevenLabs", "level": "optional",
     "purpose": "Giọng đọc cao cấp (nâng cấp sau khi bật kiếm tiền).",
     "url": "https://elevenlabs.io/app/settings/api-keys", "model_setting": "ELEVENLABS_MODEL"},
]
OPTIONS = {
    "IMAGE_PROVIDER": ["placeholder", "gemini", "openai"],
    "TTS_PROVIDER": ["edge", "elevenlabs"],
}
ALLOWED = {s["key"] for s in SERVICES} | set(DEFAULTS)


def mask(v: str | None) -> str:
    return f"…{v[-4:]}" if v and len(v) > 8 else ("đã đặt" if v else "")


def status() -> dict:
    return {
        "services": [{**s, "has": bool(os.getenv(s["key"])), "masked": mask(os.getenv(s["key"])),
                      "model": setting(s["model_setting"]) if s["model_setting"] else None} for s in SERVICES],
        "settings": {k: setting(k) for k in DEFAULTS},
        "options": OPTIONS,
    }


def save(updates: dict[str, str | None]) -> None:
    bad = set(updates) - ALLOWED
    if bad:
        raise ValueError(f"Không được phép lưu: {', '.join(sorted(bad))}")
    clean = {k: (v.strip() if isinstance(v, str) else v) for k, v in updates.items()}
    for k, v in clean.items():
        if v and any(c in v for c in "\n\r \"'"):
            raise ValueError(f"{k} chứa ký tự không hợp lệ (khoảng trắng, xuống dòng hoặc dấu nháy)")
    save_env(clean)
    from .llm import reset_client
    reset_client()


def _ok(msg: str) -> dict:
    return {"ok": True, "message": msg}


def _fail(msg: str) -> dict:
    return {"ok": False, "message": msg}


def test(key: str) -> dict:
    """Cheap, free calls that prove the key works. Never generates images or audio."""
    v = os.getenv(key)
    if not v:
        return _fail("Chưa có key")
    try:
        if key == "ANTHROPIC_API_KEY":
            import anthropic
            try:
                anthropic.Anthropic(api_key=v).models.retrieve(setting("CLAUDE_MODEL"))
            except anthropic.AuthenticationError:
                return _fail("Key sai hoặc đã bị thu hồi")
            except anthropic.NotFoundError:
                return _fail(f"Key đúng nhưng không dùng được model {setting('CLAUDE_MODEL')}")
            return _ok(f"Kết nối được · model {setting('CLAUDE_MODEL')} sẵn sàng")

        if key == "GEMINI_API_KEY":
            model = setting("GEMINI_IMAGE_MODEL")
            r = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models/{model}",
                             headers={"x-goog-api-key": v}, timeout=15)
            if r.status_code in (400, 401, 403):
                return _fail("Key sai, chưa bật Gemini API, hoặc bị giới hạn vùng")
            if r.status_code == 404:
                lst = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                                   headers={"x-goog-api-key": v}, timeout=15).json().get("models", [])
                imgs = [m["name"].split("/")[-1] for m in lst if "image" in m["name"]]
                return _fail(f"Key đúng nhưng model '{model}' không còn. Model ảnh hiện có: "
                             f"{', '.join(imgs[:6]) or 'không tìm thấy'} → đổi ở mục Model bên dưới")
            r.raise_for_status()
            return _ok(f"Kết nối được · model ảnh {model} sẵn sàng")

        if key == "OPENAI_API_KEY":
            model = setting("OPENAI_IMAGE_MODEL")
            r = requests.get(f"https://api.openai.com/v1/models/{model}",
                             headers={"Authorization": f"Bearer {v}"}, timeout=15)
            if r.status_code == 401:
                return _fail("Key sai hoặc đã bị thu hồi")
            if r.status_code == 404:
                return _fail(f"Key đúng nhưng không dùng được model {model}")
            r.raise_for_status()
            return _ok(f"Kết nối được · model {model} sẵn sàng")

        if key == "ELEVENLABS_API_KEY":
            r = requests.get("https://api.elevenlabs.io/v1/user", headers={"xi-api-key": v}, timeout=15)
            if r.status_code == 401:
                return _fail("Key sai hoặc đã bị thu hồi")
            r.raise_for_status()
            sub = r.json().get("subscription", {})
            used, limit = sub.get("character_count"), sub.get("character_limit")
            extra = f" · đã dùng {used:,}/{limit:,} ký tự tháng này" if used is not None and limit else ""
            return _ok(f"Kết nối được · gói {sub.get('tier', '?')}{extra}")

        if key == "YOUTUBE_API_KEY":
            r = requests.get("https://www.googleapis.com/youtube/v3/videos",
                             params={"part": "id", "id": "jNQXAC9IVRw", "key": v}, timeout=15)  # 1 quota unit
            if r.status_code in (400, 403):
                reason = r.json().get("error", {}).get("message", "")
                return _fail(f"Key không dùng được: {reason[:140]}")
            r.raise_for_status()
            return _ok("Kết nối được · tốn 1 / 10.000 đơn vị quota hôm nay")
    except requests.RequestException as e:
        return _fail(f"Không kết nối được: {type(e).__name__}")
    return _fail("Không hỗ trợ kiểm tra key này")
