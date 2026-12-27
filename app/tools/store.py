"""Local storage for the mock tools. Nothing here leaves the machine."""
import json
import os
import threading
from pathlib import Path

from app.tools import procurement

RUNTIME_DIR = Path(os.getenv("RUNTIME_DIR") or Path(__file__).resolve().parents[2] / "runtime")
LOCK = threading.Lock()


def find(table: str, key: str, value: str) -> dict | None:
    v = value.strip().casefold()
    return next((r for r in procurement._load(table) if r[key].casefold() == v), None)


def read(name: str) -> list[dict]:
    path = RUNTIME_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def append(name: str, row: dict) -> None:
    """Call while holding LOCK."""
    rows = [*read(name), row]
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RUNTIME_DIR / f"{name}.tmp"
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(RUNTIME_DIR / f"{name}.json")


def ok(**data) -> str:
    return json.dumps({"ok": True, **data}, ensure_ascii=False)


def fail(error: str) -> str:
    return json.dumps({"ok": False, "error": error}, ensure_ascii=False)


def rupees(paise: int) -> str:
    return f"₹{paise // 100:,}.{paise % 100:02d}"
