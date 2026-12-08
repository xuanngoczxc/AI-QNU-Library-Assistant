"""Usage analytics and voice transcription routes."""

import os
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse

from lib.usage_logger import get_usage_logger

router = APIRouter()


@router.get("/api/usage/analytics")
def usage_analytics(date_from: str = "", date_to: str = ""):
    """Public analytics page. Returns aggregated stats from usage logs.
    Optional query params: date_from, date_to (YYYY-MM-DD)."""
    try:
        return get_usage_logger().compute_analytics(date_from=date_from, date_to=date_to)
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/api/usage/recent")
def usage_recent(n: int = 20):
    """Return recent usage entries."""
    try:
        return {"entries": get_usage_logger().get_recent(n)}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/api/usage/stats")
def usage_stats():
    """Quick usage stats (from in-memory counters)."""
    try:
        return get_usage_logger().get_stats()
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/api/voice/transcribe")
async def transcribe_voice(audio: UploadFile = File(...), language: str = Form("vi")):
    try:
        from lib.voice_input import save_uploaded_audio, transcribe_audio, cleanup_audio, is_available
    except ImportError:
        raise HTTPException(503, "Voice input chưa được cài.")
    if not is_available():
        raise HTTPException(503, "Whisper model chưa load xong.")
    suffix = Path(audio.filename or "voice.webm").suffix or ".webm"
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(400, "File audio rỗng")
    tmp_path = save_uploaded_audio(audio_bytes, suffix=suffix)
    try:
        return transcribe_audio(tmp_path, language=language)
    finally:
        cleanup_audio(tmp_path)


@router.get("/api/voice/status")
async def voice_status():
    try:
        from lib.voice_input import is_available
        return {"available": is_available(), "lang": os.getenv("WHISPER_LANG", "vi")}
    except ImportError:
        return {"available": False, "error": "voice_input module not found"}
