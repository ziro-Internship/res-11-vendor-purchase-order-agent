"""Day 10: conversation memory saved to SQLite, one history per thread_id."""
import os
import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from app.tools import store


def sqlite_memory(path: str | None = None) -> SqliteSaver:
    path = path or os.getenv("MEMORY_DB") or str(store.RUNTIME_DIR / "memory.db")
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))
