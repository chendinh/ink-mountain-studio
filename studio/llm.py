"""Thin Claude wrapper: structured JSON output via streaming."""
from __future__ import annotations

import json
from typing import Type, TypeVar

import anthropic
from anthropic import transform_schema
from pydantic import BaseModel

from .config import setting

T = TypeVar("T", bound=BaseModel)

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def reset_client() -> None:
    """Forget the cached client so a key changed in Settings takes effect."""
    global _client
    _client = None


class LLMError(RuntimeError):
    pass


def generate(model_cls: Type[T], system: str, user: str, effort: str = "high", log=print) -> T:
    """Ask Claude for an object matching `model_cls`. Streams to avoid timeouts on long scripts."""
    log(f"[claude] {setting('CLAUDE_MODEL')} effort={effort} → {model_cls.__name__}")
    try:
        with client().beta.messages.stream(
            model=setting("CLAUDE_MODEL"),
            max_tokens=64000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": transform_schema(model_cls)},
            },
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        raise LLMError("ANTHROPIC_API_KEY sai hoặc chưa đặt trong .env") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Claude API đang giới hạn tốc độ, thử lại sau ít phút") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"Claude API lỗi {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Không kết nối được Claude API (kiểm tra mạng)") from e
    except TypeError as e:  # SDK raises this when no credentials are configured at all
        if "authentication" not in str(e):
            raise
        raise LLMError("Chưa cấu hình Claude: thêm ANTHROPIC_API_KEY vào file .env rồi khởi động lại dashboard "
                       "(hoặc nhờ Claude Code viết trực tiếp – xem Cẩm nang)") from e

    if msg.stop_reason == "refusal":
        raise LLMError("Claude từ chối yêu cầu này – hãy điều chỉnh đề bài")
    if msg.stop_reason == "max_tokens":
        raise LLMError("Kết quả quá dài, bị cắt – giảm số cảnh/độ dài tập")
    text = next(b.text for b in msg.content if b.type == "text")
    u = msg.usage
    log(f"[claude] tokens in={u.input_tokens} out={u.output_tokens}")
    return model_cls.model_validate(json.loads(text))
