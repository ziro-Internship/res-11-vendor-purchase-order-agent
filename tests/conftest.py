import sys
from pathlib import Path

# Make "import app" work when running pytest from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os

import pytest

os.environ["MEMORY_DB"] = ":memory:"  # before app.api is imported


@pytest.fixture(autouse=True)
def runtime_dir(tmp_path, monkeypatch):
    """Keep mock messages, payments and events out of the repo during tests."""
    from app.tools import store

    monkeypatch.setattr(store, "RUNTIME_DIR", tmp_path / "runtime")
    return tmp_path / "runtime"
