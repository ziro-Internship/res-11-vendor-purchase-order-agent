import time
from concurrent.futures import ThreadPoolExecutor

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graph import MAX_STEPS, build_graph
from app.service import ask, decide
from app.tools import store

SEND = ("send_message", {"vendor_id": "V001", "text": "Hi"})
FIND = ("search_items", {"query": "glove"})


class Model:
    """Returns one scripted step per call: a tool call, text, or an exception."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.inputs = []

    def bind_tools(self, _):
        return self

    def invoke(self, messages):
        self.inputs.append(messages)
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            return AIMessage(content=step)
        return AIMessage(content="", tool_calls=[{"name": step[0], "args": step[1], "id": f"c{len(self.inputs)}"}])


def cfg(thread):
    return {"configurable": {"thread_id": thread}}


def path(graph, payload, thread):
    return [node for chunk in graph.stream(payload, cfg(thread), stream_mode="updates")
            for node in chunk if node != "__interrupt__"]


def say(text="go"):
    return {"messages": [HumanMessage(content=text)]}


def assert_calls_answered(messages):
    for i, m in enumerate(messages):
        for n, call in enumerate(getattr(m, "tool_calls", []), 1):
            assert isinstance(messages[i + n], ToolMessage) and messages[i + n].tool_call_id == call["id"]


def test_final_answer_route():
    assert path(build_graph(Model("Hello")), say(), "a") == ["begin", "input_guard", "agent"]


def test_tool_result_returns_to_model():
    model = Model(FIND, ("lookup_vendor", {"id_or_name": "V001"}), "Done")
    graph = build_graph(model)
    assert path(graph, say(), "b") == ["begin", "input_guard", "agent", "tool_guard", "approval", "tools", "agent",
                                      "tool_guard", "approval", "tools", "agent"]
    assert model.inputs[1][-1].type == "tool" and "Surgical gloves" in model.inputs[1][-1].content
    assert graph.get_state(cfg("b")).values["steps"] == 3


def test_approval_pauses_then_resumes(runtime_dir):
    graph = build_graph(Model(SEND, "Recorded"))
    assert path(graph, say(), "c") == ["begin", "input_guard", "agent", "tool_guard", "approval"]
    assert graph.get_state(cfg("c")).values["pending_action"]["name"] == "send_message"
    assert not runtime_dir.exists()
    graph.update_state(cfg("c"), {"approved": True}, as_node="agent")
    assert path(graph, None, "c") == ["tool_guard", "approval", "tools", "agent"]
    state = graph.get_state(cfg("c")).values
    assert state["approved"] is False and state["pending_action"] is None
    assert len(store.read("outbox")) == 1


def test_new_message_cancels_unanswered_call(runtime_dir):
    model = Model(SEND, "Cancelled it")
    graph = build_graph(model)
    graph.invoke(say(), cfg("d"))
    out = graph.invoke(say("never mind"), cfg("d"))
    assert_calls_answered(model.inputs[-1])
    assert model.inputs[-1][-1].content == "never mind"
    assert out["pending_action"] is None and not runtime_dir.exists()


def test_step_limit_ends_looping_turn():
    model = Model(FIND)
    graph = build_graph(model)
    out = ask(graph, "e", "loop")
    assert out.status == "error" and "too many steps" in out.reply
    assert len(model.inputs) == MAX_STEPS
    assert_calls_answered(graph.get_state(cfg("e")).values["messages"])
    ask(graph, "e", "again")  # the count restarts each turn
    assert len(model.inputs) == 2 * MAX_STEPS


def test_model_error_route_and_recovery():
    graph = build_graph(Model(RuntimeError("secret"), "Back"))
    assert path(graph, say(), "f") == ["begin", "input_guard", "agent", "error"]
    out = ask(graph, "f", "retry")
    assert out.reply == "Back" and graph.get_state(cfg("f")).values["error"] is None


def test_empty_reply_is_an_error():
    assert ask(build_graph(Model("")), "g", "hi").status == "error"


def test_model_failure_after_action_keeps_action_status(runtime_dir):
    graph = build_graph(Model(SEND, RuntimeError("down")))
    ask(graph, "h", "send")
    out = decide(graph, "h", True)
    assert out.status == "success" and "language model" in out.reply
    assert len(store.read("outbox")) == 1


def test_tool_error_returns_to_model():
    model = Model(("lookup_vendor", {}), "Which vendor?")
    out = ask(build_graph(model), "i", "look up")
    assert model.inputs[1][-1].status == "error"
    assert out.reply == "Which vendor?" and out.status == "error"


def test_two_approvals_at_once_run_once(runtime_dir, monkeypatch):
    graph = build_graph(Model(SEND, "Recorded"))
    ask(graph, "j", "send")
    real = store.append

    def slow(name, row):
        time.sleep(0.2)
        real(name, row)

    monkeypatch.setattr(store, "append", slow)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: decide(graph, "j", True), range(2)))
    assert sorted(r.status for r in results) == ["no_action", "success"]
    assert len(store.read("outbox")) == 1
