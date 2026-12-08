"""
lib/sqlite_store.py — Thread-safe & multi-worker-safe SQLite persistence (WAL mode)
for session history, Dialogue State Tracking (DST), and admin tokens.
"""

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from .config import is_vercel_runtime

_DB_PATH = Path(__file__).resolve().parent.parent / "storage" / "app_state.db"
_LOCK = threading.Lock()
_INITIALIZED = False


def _get_conn() -> Optional[sqlite3.Connection]:
    if is_vercel_runtime():
        return None
    try:
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(_DB_PATH), timeout=5.0, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn
    except Exception:
        return None


def init_sqlite_store() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    with _LOCK:
        if _INITIALIZED:
            return
        conn = _get_conn()
        if conn is None:
            return
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS session_history (
                    session_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dialogue_states (
                    session_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS admin_tokens (
                    token TEXT PRIMARY KEY,
                    created_at REAL NOT NULL
                );
                """
            )
            conn.commit()
            _INITIALIZED = True
        except Exception:
            pass
        finally:
            conn.close()


def load_kv_json(table: str, session_id: str) -> Optional[Any]:
    if not session_id or table not in ("session_history", "dialogue_states"):
        return None
    init_sqlite_store()
    conn = _get_conn()
    if conn is None:
        return None
    try:
        cur = conn.execute(f"SELECT data FROM {table} WHERE session_id = ?", (session_id,))
        row = cur.fetchone()
        return json.loads(row[0]) if row else None
    except Exception:
        return None
    finally:
        conn.close()


def save_kv_json(table: str, session_id: str, payload: Any, max_rows: int = 2000) -> None:
    if not session_id or table not in ("session_history", "dialogue_states"):
        return
    init_sqlite_store()
    conn = _get_conn()
    if conn is None:
        return
    try:
        now = time.time()
        encoded = json.dumps(payload, ensure_ascii=False, default=str)
        with _LOCK:
            conn.execute(
                f"INSERT INTO {table} (session_id, data, updated_at) VALUES (?, ?, ?) "
                f"ON CONFLICT(session_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
                (session_id, encoded, now),
            )
            # Periodic bounded cleanup when exceeding max_rows
            cnt = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if cnt > max_rows + 100:
                conn.execute(
                    f"DELETE FROM {table} WHERE session_id IN ("
                    f"SELECT session_id FROM {table} ORDER BY updated_at ASC LIMIT ?"
                    f")",
                    (cnt - max_rows,),
                )
            conn.commit()
    except Exception:
        pass
    finally:
        conn.close()


def load_admin_tokens_db() -> list[str]:
    init_sqlite_store()
    conn = _get_conn()
    if conn is None:
        return []
    try:
        rows = conn.execute("SELECT token FROM admin_tokens").fetchall()
        return [r[0] for r in rows if r and r[0]]
    except Exception:
        return []
    finally:
        conn.close()


def save_admin_token_db(token: str) -> None:
    if not token:
        return
    init_sqlite_store()
    conn = _get_conn()
    if conn is None:
        return
    try:
        with _LOCK:
            conn.execute(
                "INSERT OR IGNORE INTO admin_tokens (token, created_at) VALUES (?, ?)",
                (token, time.time()),
            )
            conn.commit()
    except Exception:
        pass
    finally:
        conn.close()


def delete_admin_token_db(token: str) -> None:
    if not token:
        return
    init_sqlite_store()
    conn = _get_conn()
    if conn is None:
        return
    try:
        with _LOCK:
            conn.execute("DELETE FROM admin_tokens WHERE token = ?", (token,))
            conn.commit()
    except Exception:
        pass
    finally:
        conn.close()
