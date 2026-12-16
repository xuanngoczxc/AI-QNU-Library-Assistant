"""
lib/config.py — Environment variables, API keys, feature flags.
Zero business logic, zero FastAPI imports.
"""

import os
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "qnu/qwen3.8-27b-q4").strip()
_raw_fallback = os.getenv("OPENROUTER_FALLBACK_MODELS", "").strip()
OPENROUTER_FALLBACK_MODELS = [
    m.strip()
    for m in _raw_fallback.split(",")
    if m.strip()
] if _raw_fallback else [
    "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-3.1-flash-lite-preview",
    "kr/claude-sonnet-4.5",
]

def _format_qnu_model_label(model_id: str) -> str:
    short = model_id.split("/", 1)[-1]
    if "qwen4-35b-a3b" in short:
        return "Qwen 4 35B-A3B (QNU)"
    if "qwen3.8-27b" in short:
        return "Qwen 3.8 27B (QNU)"
    return f"{short} (QNU)"


AVAILABLE_MODELS = [
    {"id": OPENROUTER_MODEL, "label": _format_qnu_model_label(OPENROUTER_MODEL), "provider": "QNU Local"},
    {"id": "gemini/gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash Lite", "provider": "Google"},
    {"id": "gemini/gemini-3.1-flash-lite-preview", "label": "Gemini 3.1 Flash Lite", "provider": "Google"},
    {"id": "kr/claude-sonnet-4.5", "label": "Claude Sonnet 4.5", "provider": "Anthropic"},
]
# Deduplicate in case OPENROUTER_MODEL is changed to one of the above
_seen_mids = set()
AVAILABLE_MODELS = [
    m for m in AVAILABLE_MODELS
    if not (m["id"] in _seen_mids or _seen_mids.add(m["id"]))
]
ALLOWED_MODEL_IDS = {m["id"] for m in AVAILABLE_MODELS}

_raw_base = os.getenv("OPENROUTER_BASE_URL", "https://qnu-9router.duckdns.org/v1").strip().rstrip("/")
if _raw_base.endswith("/chat/completions"):
    _raw_base = _raw_base[:-len("/chat/completions")].rstrip("/")
OPENROUTER_BASE_URL = _raw_base

OPENROUTER_APP_TITLE = os.getenv("OPENROUTER_APP_TITLE", "QNU Library Assistant")
OPENROUTER_HTTP_REFERER = os.getenv("OPENROUTER_HTTP_REFERER", "http://localhost:8000")

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123").strip()

LLM_CIRCUIT_THRESHOLD = int(os.getenv("LLM_CIRCUIT_THRESHOLD", "5"))
LLM_CIRCUIT_COOLDOWN = int(os.getenv("LLM_CIRCUIT_COOLDOWN", "60"))

MAX_HISTORY = 3

VERCEL_READ_ONLY_MESSAGE = (
    "Bản demo trên Vercel chạy ở chế độ read-only: không thể upload hoặc xóa PDF "
    "vì Vercel Functions chỉ có filesystem tạm thời. Hãy deploy lên server riêng "
    "hoặc dùng storage ngoài nếu cần chức năng này."
)


def is_vercel_runtime() -> bool:
    return os.getenv("VERCEL") == "1" or bool(os.getenv("VERCEL_ENV"))
