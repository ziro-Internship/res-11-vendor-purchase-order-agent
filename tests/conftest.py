import sys
from pathlib import Path

# Make "import app" work when running pytest from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os

import pytest

os.environ["MEMORY_DB"] = ":memory:"  # before app.api is imported
# Empty values stop a local .env from making tests call a real model or send traces.
for _name in ("LLM_MODEL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
    os.environ[f"ORIGINAL_{_name}"] = os.environ.get(_name, "")  # for tests/integration
    os.environ[_name] = ""


@pytest.fixture(autouse=True)
def runtime_dir(tmp_path, monkeypatch):
    """Keep mock messages, payments and events out of the repo during tests."""
    from app.tools import store

    monkeypatch.setattr(store, "RUNTIME_DIR", tmp_path / "runtime")
    return tmp_path / "runtime"
