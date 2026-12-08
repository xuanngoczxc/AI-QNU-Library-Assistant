"""Modular FastAPI routers extracted from app.py."""

from .usage_voice_router import router as usage_voice_router
from .digital_docs_router import router as digital_docs_router
from .batch_test_router import create_batch_test_router

__all__ = [
    "usage_voice_router",
    "digital_docs_router",
    "create_batch_test_router",
]
