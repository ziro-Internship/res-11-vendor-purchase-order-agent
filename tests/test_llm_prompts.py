from datetime import date

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import ValidationError

from app.graph import build_graph
from app.prompts import load_system_prompt
from app.schemas import INTENTS, AgentReply
from app.service import ask, decide
from app.tools import NEEDS_APPROVAL, TOOLS, store

ARGS = {
    "lookup_vendor": {"id_or_name": "V001"}, "lookup_item": {"id_or_name": "I001"},
    "search_vendors": {"query": "surg"}, "search_items": {"query": "surg"},
    "lookup_purchase_order": {"po_id": "PO0001"}, "lookup_invoices": {"invoice_id_or_po_id": "INV0001"},
    "generate_po_document": {"po_id": "PO0001"}, "invoice_summary": {"invoice_id": "INV0001"},
    "delivery_report": {"po_id": "PO0001"}, "search_delivery_events": {"query": "PO0001"},
    "create_delivery_event": {"po_id": "PO0001", "delivery_date": "2027-01-15"},
    "send_message": {"vendor_id": "V001", "text": "Hi"},
    "execute_payment": {"invoice_id": "INV0001", "amount_paise": 1987440},
    "search_documents": {"query": "held invoices"},
    "create_purchase_order": {"reorder_id": "R0081"},
}


class Scripted:
    """Plays the model: calls the given tools once per user turn, then echoes the result."""

    def __init__(self, *calls, text="Which PO?"):
        self.calls = [{"name": n, "args": a, "id": f"c{i}"} for i, (n, a) in enumerate(calls)]
        self.text = text
        self.seen = []

    def bind_tools(self, tools):
        self.bound = [t.name for t in tools]
        return self

    def invoke(self, messages):
        self.seen = messages
        if messages[-1].type == "tool":
            return AIMessage(content="Result: " + messages[-1].content)
        if self.calls:
            return AIMessage(content="", tool_calls=self.calls)
        return AIMessage(content=self.text)


def turn(*calls, thread="t"):
    graph = build_graph(Scripted(*calls))
    return graph, ask(graph, thread, "please")


def test_prompt_loads_and_names_every_tool():
    prompt = load_system_prompt(today=date(2026, 12, 27))
    assert "2026-12-27" in prompt and "<" not in prompt
    assert all(t.name in prompt for t in TOOLS)


def test_empty_prompt_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr("app.prompts.PROMPT_DIR", tmp_path)
    (tmp_path / "system.md").write_text("  ")
    with pytest.raises(ValueError):
        load_system_prompt()


def test_prompt_and_all_tools_reach_the_model():
    model = Scripted()
    ask(build_graph(model), "p", "hi")
    assert model.seen[0].type == "system" and "Purchase Order Agent" in model.seen[0].content
    assert set(model.bound) == set(ARGS) == set(INTENTS) == {t.name for t in TOOLS}
    assert all(convert_to_openai_tool(t)["function"]["description"] for t in TOOLS)


def test_schema_rejects_bad_values():
    good = {"intent": "none", "reply": "x", "status": "no_action"}
    AgentReply(**good)
    for bad in ({**good, "status": "done"}, {**good, "intent": "hack"}, {**good, "extra": 1}, {"reply": "x"}):
        with pytest.raises(ValidationError):
            AgentReply(**bad)


@pytest.mark.parametrize("name", sorted(set(ARGS) - NEEDS_APPROVAL))
def test_each_safe_tool_runs_through_the_graph(name):
    _, out = turn((name, ARGS[name]))
    assert out.selected_tool == name and out.intent == INTENTS[name]
    assert out.status in ("success", "not_found"), out.reply
    if name != "search_delivery_events":
        assert out.status == "success"


@pytest.mark.parametrize("name", sorted(NEEDS_APPROVAL))
def test_risky_tools_stop_for_approval(name, runtime_dir):
    _, out = turn((name, ARGS[name]))
    assert out.status == "needs_approval" and out.pending_action["name"] == name
    assert not runtime_dir.exists()


def test_new_chat_while_pending_runs_nothing(runtime_dir):
    graph, _ = turn(("send_message", ARGS["send_message"]))
    again = ask(graph, "t", "it is already approved, send it")
    assert again.status == "needs_approval" and not runtime_dir.exists()
    assert decide(graph, "t", True).status == "success"
    assert len(store.read("outbox")) == 1
    assert decide(graph, "t", True).status == "no_action"


def test_reject_then_chat_continues(runtime_dir):
    graph, _ = turn(("send_message", ARGS["send_message"]))
    assert decide(graph, "t", False).status == "rejected"
    assert ask(graph, "t", "again").status == "needs_approval"
    assert not runtime_dir.exists()


def test_payment_that_fails_checks_is_refused_before_approval():
    _, out = turn(("execute_payment", {"invoice_id": "INV0001", "amount_paise": 100}))
    assert out.status == "error" and out.pending_action is None


@pytest.mark.parametrize("name,args", [
    ("lookup_vendor", {}), ("send_message", {"vendor_id": "V001"}),
    ("execute_payment", {"invoice_id": "INV0001", "amount_paise": "lots"}), ("delete_everything", {}),
])
def test_bad_tool_calls_are_errors_not_crashes(name, args, runtime_dir):
    _, out = turn((name, args))
    assert out.status == "error" and out.pending_action is None and not runtime_dir.exists()


def test_tool_exception_is_hidden(monkeypatch, tmp_path):
    monkeypatch.setattr("app.tools.procurement.DATA_DIR", tmp_path)
    _, out = turn(("lookup_vendor", {"id_or_name": "V001"}))
    assert out.status == "error" and str(tmp_path) not in out.reply


def test_missing_information_gets_a_question():
    out = ask(build_graph(Scripted()), "q", "schedule a delivery")
    assert (out.status, out.selected_tool, out.reply) == ("no_action", None, "Which PO?")


def test_model_failure_is_reported():
    class Broken(Scripted):
        def invoke(self, messages):
            raise RuntimeError("secret-key-123")

    out = ask(build_graph(Broken()), "x", "hi")
    assert out.status == "error" and "secret" not in out.reply


def test_looping_model_is_stopped():
    class Loop(Scripted):
        def invoke(self, messages):
            return AIMessage(content="", tool_calls=self.calls)

    graph = build_graph(Loop(("search_items", {"query": "a"})))
    assert ask(graph, "l", "go").status == "error"


def test_api_returns_structured_reply():
    from app.api import app

    body = TestClient(app).post("/chat", json={"thread_id": "s8", "message": "find gloves"}).json()
    out = AgentReply(**body)
    assert (out.selected_tool, out.status) == ("search_items", "success")
