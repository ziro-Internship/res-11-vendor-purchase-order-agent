"""Prompt loading (Day 8)."""
from datetime import date
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent


def load_system_prompt(name: str = "system.md", today: date | None = None) -> str:
    text = (PROMPT_DIR / name).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Prompt {name} is empty")
    return f"{text}\n\nToday's date: {(today or date.today()).isoformat()}"
