import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage

from app import retry
from app.api import app
from app.graph import build_graph
from app.llm import OfflineLLM
from app.memory import sqlite_memory
from app.service import _sources, _status, ask, decide
from app.tools import store

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def sleeps(monkeypatch):
    waited = []
    monkeypatch.setattr(retry.time, "sleep", waited.append)
    return waited


class Flaky(OfflineLLM):
    def __init__(self, *errors):
        self.errors, self.calls = list(errors), 0

    def invoke(self, messages):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return super().invoke(messages)


class RateLimit(Exception):
    status_code = 429


@pytest.mark.parametrize("body", [
    b'{"thread_id":"a","message":"\\ud800"}', b'{"thread_id":"\\ud800","message":"hi"}',
    b'{"thread_id":"  ","message":"hi"}', b'{"thread_id":"a","message":""}', b'{"thread_id":"a","message":5}',
    b'{"thread_id":"a","message":null}', b"[]", b"not json", b"",
    json.dumps({"thread_id": "a", "message": "x" * 4001}).encode(),
    json.dumps({"thread_id": "x" * 101, "message": "hi"}).encode(),
    b'{"thread_id":"a","message":"hi","\\ud800":1}',
])
def test_malformed_requests_never_crash(body):
    res = client.post("/chat", content=body, headers={"content-type": "application/json"})
    assert res.status_code < 500
    if res.status_code == 422:
        assert all("input" not in e for e in res.json()["detail"])


@pytest.mark.parametrize("error", [ConnectionError(), TimeoutError(), RateLimit()])
def test_transient_model_errors_are_retried(error, sleeps):
    model = Flaky(error, error)
    assert ask(build_graph(model), "t", "find gloves").status == "success"
    assert sleeps == [0.5, 1.0]


def test_retries_are_bounded(sleeps):
    model = Flaky(*[ConnectionError()] * 10)
    assert ask(build_graph(model), "t", "find gloves").status == "error"
    assert model.calls == retry.ATTEMPTS and len(sleeps) == retry.ATTEMPTS - 1


def test_permanent_errors_are_not_retried(sleeps):
    model = Flaky(ValueError("bad key"))
    ask(build_graph(model), "t", "hi")
    assert model.calls == 1 and sleeps == []


def test_model_failure_after_send_does_not_send_again():
    class DiesAfterTool(OfflineLLM):
        def invoke(self, messages):
            if messages[-1].type == "tool":
                raise ConnectionError
            return super().invoke(messages)

    graph = build_graph(DiesAfterTool())
    ask(graph, "t", "send V001: hello")
    assert decide(graph, "t", True).status == "success"
    assert decide(graph, "t", True).status == "no_action"
    assert len(store.read("outbox")) == 1


def test_failing_send_is_not_retried(monkeypatch):
    calls = []

    def boom(name, row):
        calls.append(name)
        raise OSError("/secret/path")

    monkeypatch.setattr(store, "append", boom)
    graph = build_graph()
    ask(graph, "t", "send V001: hello")
    out = decide(graph, "t", True)
    assert out.status == "error" and calls == ["outbox"] and "secret" not in out.reply
    assert "outcome is unknown" in out.reply


def test_database_failure_is_safe_and_pending_survives(monkeypatch):
    graph = build_graph(checkpointer=sqlite_memory(":memory:"))
    ask(graph, "t", "send V001: hello")

    def broken(*_args, **_kwargs):
        raise OSError("disk")

    with monkeypatch.context() as m:
        m.setattr(graph, "get_state", broken)
        assert decide(graph, "t", True).status == "error"
        assert ask(graph, "t", "hi").status == "error"
    assert store.read("outbox") == []
    assert ask(graph, "t", "hi").status == "needs_approval"


def test_unreadable_records_while_pending(monkeypatch, tmp_path, runtime_dir):
    graph = build_graph()
    ask(graph, "t", "pay INV0001 1987440")
    monkeypatch.setattr("app.tools.procurement.DATA_DIR", tmp_path)
    assert "Reject it" in ask(graph, "t", "hi").reply
    assert decide(graph, "t", True).status == "error"
    assert not list(runtime_dir.glob("payments/*.json"))


@pytest.mark.parametrize("content", ["", "oops", "[1]", "null", "3", "{}"])
def test_malformed_tool_output_is_an_error(content):
    message = ToolMessage(content=content, tool_call_id="c", name="search_documents")
    assert _status(message) == "error" and _sources([message]) == []


@pytest.mark.parametrize("results", [None, "x", [1], [{"source": 1}], [{}]])
def test_malformed_document_results_give_no_sources(results):
    content = json.dumps({"found": True, "results": results})
    assert _sources([ToolMessage(content=content, tool_call_id="c", name="search_documents")]) == []


def test_one_bad_document_does_not_break_search(monkeypatch, tmp_path):
    (tmp_path / "bad.md").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "good.md").write_text("# G\n\n## Held invoices\nHeld invoices wait.")
    monkeypatch.setattr("app.tools.knowledge.KNOWLEDGE_DIR", tmp_path)
    out = ask(build_graph(), "t", "policy on held invoices")
    assert [s.source for s in out.sources] == ["good.md#Held invoices"]


def test_logs_do_not_contain_secrets(caplog):
    ask(build_graph(Flaky(ValueError("sk-SECRET-123"))), "t", "my private note")
    assert "SECRET" not in caplog.text and "private note" not in caplog.text


def test_non_message_reply_from_model_is_handled():
    class Wrong(OfflineLLM):
        def invoke(self, messages):
            return None

    assert ask(build_graph(Wrong()), "t", "hi").status == "error"


def test_unanswered_call_is_not_reported_as_unexecuted():
    class Call(OfflineLLM):
        def invoke(self, messages):
            if messages[-1].type == "human" and messages[-1].content == "go":
                return AIMessage(content="", tool_calls=[
                    {"name": "send_message", "args": {"vendor_id": "V001", "text": "x"}, "id": "c"}])
            return AIMessage(content="ok")

    graph = build_graph(Call())
    config = {"configurable": {"thread_id": "t"}}
    graph.invoke({"messages": [("user", "go")]}, config)
    out = graph.invoke({"messages": [("user", "next")]}, config)
    cancelled = next(m for m in out["messages"] if m.type == "tool")
    assert "Check the records" in cancelled.content
