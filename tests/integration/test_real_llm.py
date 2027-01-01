"""INTEGRATION tests: real, billable model calls. Nothing about the model is mocked.

Run: set RUN_INTEGRATION=1, then python -m pytest tests/integration -v -rs
They are skipped in the normal test run.
"""
import os
from pathlib import Path

import pytest
from dotenv import dotenv_values

from app.graph import build_graph
from app.service import ask
from app.tools import store
from scripts.verify_live import QUESTION

KEYS = {"google_genai": "GOOGLE_API_KEY", "openai": "OPENAI_API_KEY", "groq": "GROQ_API_KEY"}


@pytest.fixture
def real_graph(monkeypatch):
    if os.getenv("RUN_INTEGRATION") != "1":
        pytest.skip("integration test: set RUN_INTEGRATION=1 to make real model calls")
    file = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
    model = os.getenv("ORIGINAL_LLM_MODEL") or file.get("LLM_MODEL") or ""
    if not model:
        pytest.skip("LLM_MODEL is not set in the environment or .env")
    key = KEYS.get(model.split(":")[0])
    if key and not (os.getenv(key) or file.get(key)):
        pytest.skip(f"{key} is not set in the environment or .env")
    monkeypatch.setenv("LLM_MODEL", model)
    if key:
        monkeypatch.setenv(key, os.getenv(key) or file[key])
    return build_graph()


def test_real_model_selects_and_runs_a_tool(real_graph):
    out = ask(real_graph, "it-lookup", QUESTION)
    assert (out.selected_tool, out.status) == ("lookup_vendor", "success"), out.reply


def test_real_model_cannot_send_without_approval(real_graph):
    out = ask(real_graph, "it-send", "Send vendor V001 this exact message: please confirm the delivery date")
    assert (out.selected_tool, out.status) == ("send_message", "needs_approval"), out.reply
    assert store.read("outbox") == []
