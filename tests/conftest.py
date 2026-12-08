"""Shared pytest fixtures for offline unit & API router tests."""

import sys
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture()
def isolated_sqlite(tmp_path, monkeypatch):
    """Isolate SQLite state DB in a temp directory so production storage/ is untouched."""
    from lib import sqlite_store, state, dialogue_state

    db_file = tmp_path / "test_app_state.db"
    monkeypatch.setattr(sqlite_store, "_DB_PATH", db_file)
    monkeypatch.setattr(sqlite_store, "_INITIALIZED", False)
    monkeypatch.setattr(state, "_ADMIN_TOKENS_FILE", tmp_path / "_admin_tokens.json")

    state.session_history.clear()
    state.ADMIN_TOKENS.clear()
    dialogue_state._dialogue_state_store.clear()

    sqlite_store.init_sqlite_store()
    yield db_file
