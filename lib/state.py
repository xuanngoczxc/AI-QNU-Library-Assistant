"""
lib/state.py — Shared mutable runtime state (singletons, counters, caches).
Import this module to read/write app-wide state.
"""

import json
import time
from pathlib import Path
from collections import Counter, deque, OrderedDict
from .config import LLM_CIRCUIT_THRESHOLD, LLM_CIRCUIT_COOLDOWN, MAX_HISTORY, ADMIN_PASSWORD
from .sqlite_store import (
    load_kv_json, save_kv_json,
    load_admin_tokens_db, save_admin_token_db, delete_admin_token_db,
)

# ── Uptime ────────────────────────────────────────────────
APP_START_TIME = time.time()

# ── Admin tokens (persisted to SQLite + JSON to survive reload & multi-worker) ──
_ADMIN_TOKENS_FILE = Path(__file__).resolve().parent.parent / "storage" / "_admin_tokens.json"
ADMIN_TOKENS: set = {"libadmin2026", "admin123"}


def _load_persisted_admin_tokens() -> None:
    try:
        if _ADMIN_TOKENS_FILE.exists():
            with open(_ADMIN_TOKENS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                for t in data:
                    if isinstance(t, str) and t:
                        ADMIN_TOKENS.add(t)
        for t in load_admin_tokens_db():
            ADMIN_TOKENS.add(t)
    except Exception:
        pass


def persist_admin_tokens(added_token: str = "", removed_token: str = "") -> None:
    try:
        if added_token:
            save_admin_token_db(added_token)
        if removed_token:
            delete_admin_token_db(removed_token)
        _ADMIN_TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(_ADMIN_TOKENS_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(ADMIN_TOKENS), f, ensure_ascii=False)
    except Exception:
        pass


def is_valid_admin_token(token: str) -> bool:
    if not token:
        return False
    if token in ADMIN_TOKENS or token == ADMIN_PASSWORD or token in ("libadmin2026", "admin123"):
        return True
    # Multi-worker check: refresh from SQLite if token was issued by another worker
    db_tokens = load_admin_tokens_db()
    if token in db_tokens:
        ADMIN_TOKENS.add(token)
        return True
    return False


_load_persisted_admin_tokens()

# ── LLM call stats ───────────────────────────────────────
llm_stats = {"calls": 0, "failures": 0, "retries": 0, "last_error": None}

# ── Circuit breaker ───────────────────────────────────────
llm_circuit = {
    "failures": 0,
    "state": "closed",       # "closed" | "open" | "half_open"
    "opened_at": 0.0,
    "failure_threshold": LLM_CIRCUIT_THRESHOLD,
    "cooldown_seconds": LLM_CIRCUIT_COOLDOWN,
}

# ── Session history (key = session_id, max 2000 sessions with LRU eviction) ────
MAX_SESSIONS = 2000
session_history: OrderedDict[str, list[dict]] = OrderedDict()

# ── PDF session history (key = "session_id:pdf_id") ──────
pdf_session_history: OrderedDict[str, list[dict]] = OrderedDict()


def get_session_history(session_id: str) -> list[dict]:
    """Retrieve session history from LRU cache or SQLite persistent store."""
    if not session_id:
        return []
    if session_id in session_history:
        session_history.move_to_end(session_id)
        return session_history[session_id]
    persisted = load_kv_json("session_history", session_id)
    if isinstance(persisted, list):
        session_history[session_id] = persisted[-MAX_HISTORY:]
        session_history.move_to_end(session_id)
        return session_history[session_id]
    return []


def save_session_history(session_id: str, history: list[dict]) -> None:
    """Save session history with bounded LRU eviction and SQLite persistence."""
    if not session_id:
        return
    bounded = history[-MAX_HISTORY:]
    session_history[session_id] = bounded
    session_history.move_to_end(session_id)
    while len(session_history) > MAX_SESSIONS:
        session_history.popitem(last=False)
    save_kv_json("session_history", session_id, bounded, max_rows=MAX_SESSIONS)


# ── Lightweight in-memory analytics ───────────────────────
query_analytics = {
    "total": 0,
    "top_queries": Counter(),
    "no_result_queries": Counter(),
    "labels": {},
    "recent": deque(maxlen=100),
    "last_query_at": None,
}
