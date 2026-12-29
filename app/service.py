"""One entry point for a chat turn and for an approval, returning AgentReply."""
import json
import logging
import threading
from collections import defaultdict

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graph import reject
from app.schemas import INTENTS, AgentReply
from app.tools import store
from app.tools.store import rupees

log = logging.getLogger(__name__)
REJECTED = "Rejected by a human. Not executed."
# One turn at a time per chat, so two approvals cannot run the same action twice.
_LOCKS: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _status(message: ToolMessage) -> str:
    if message.content == REJECTED:
        return "rejected"
    if message.status == "error":
        return "error"
    try:
        data = json.loads(message.content)
    except (TypeError, ValueError):
        return "error"
    if data.get("ok") is False:
        return "error"
    return "not_found" if data.get("found") is False else "success"


def _sources(results: list[ToolMessage]) -> list[dict]:
    """Passages retrieved this turn, taken from tool results so citations cannot be invented."""
    found = {}
    for m in results:
        if m.name == "search_documents" and _status(m) == "success":
            found.update({hit["source"]: hit for hit in json.loads(m.content)["results"]})
    return list(found.values())


def _approval_text(call: dict) -> str:
    args = call["args"]
    if call["name"] == "execute_payment":
        inv = store.find("invoices", "invoice_id", args["invoice_id"])
        vendor = store.find("vendors", "vendor_id", inv["vendor_id"])
        detail = (f"pay invoice {inv['invoice_id']} for {inv['po_id']} to {vendor['name']} ({vendor['vendor_id']}), "
                  f"{rupees(args['amount_paise'])} (mock)")
    else:
        detail = f"send to vendor {args['vendor_id']} (mock): {args['text']}"
    return f"Approval needed: {detail}. Nothing has been executed."


def _reply(state: dict) -> AgentReply:
    messages = state["messages"]
    start = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
    pending = state.get("pending_action")
    results = [m for m in messages[start:] if isinstance(m, ToolMessage)]
    tool = pending["name"] if pending else results[-1].name if results else None
    status = "needs_approval" if pending else _status(results[-1]) if results else "no_action"
    last = messages[-1]
    if pending:
        text = _approval_text(pending)
    else:
        text = str(last.text) if isinstance(last, AIMessage) else ""
        error = state.get("error")
        # If a tool already ran and only the model's follow-up failed, keep the tool's status.
        if error in ("step_limit", "blocked_input") or (error and not results):
            status = "error"
    text = text or "I have no answer. Please rephrase."
    sources = _sources(results)
    if sources and not pending:
        text += "\n\nSources: " + "; ".join(s["source"] for s in sources)
    return AgentReply(intent=INTENTS.get(tool, "none"), reply=text, selected_tool=tool, status=status,
                      pending_action=pending, sources=sources)


def _run(graph, payload, config) -> AgentReply:
    try:
        return _reply(graph.invoke(payload, config))
    except Exception:  # keep provider or graph details out of the reply
        log.exception("Agent turn failed")
        state = graph.get_state(config).values
        last = (state.get("messages") or [None])[-1]
        if isinstance(last, AIMessage) and last.tool_calls:  # never leave a call that could run later
            refused = [ToolMessage(content="Not executed.", tool_call_id=c["id"], name=c["name"]) for c in last.tool_calls]
            graph.update_state(config, {"messages": refused, "pending_action": None, "approved": False}, as_node="tools")
        return AgentReply(intent="none", status="error",
                          reply="Something went wrong. Check the records before trying again.")


def ask(graph, thread_id: str, text: str) -> AgentReply:
    with _LOCKS[thread_id]:
        return _ask(graph, thread_id, text)


def decide(graph, thread_id: str, approve: bool, action_id: str | None = None) -> AgentReply:
    with _LOCKS[thread_id]:
        return _decide(graph, thread_id, approve, action_id)


def _ask(graph, thread_id: str, text: str) -> AgentReply:
    config = _config(thread_id)
    state = graph.get_state(config).values
    if state.get("pending_action"):  # hold the chat until a person decides
        pending = state["pending_action"]
        return AgentReply(intent=INTENTS[pending["name"]], selected_tool=pending["name"], status="needs_approval",
                          pending_action=pending,
                          reply=f"{_approval_text(pending)} Approve or reject it first.")
    return _run(graph, {"messages": [HumanMessage(content=text)]}, config)


def _decide(graph, thread_id: str, approve: bool, action_id: str | None) -> AgentReply:
    config = _config(thread_id)
    pending = graph.get_state(config).values.get("pending_action")
    if not pending:
        return AgentReply(intent="none", status="no_action", reply="There is nothing waiting for approval.")
    if action_id is not None and action_id != pending["id"]:
        return AgentReply(intent=INTENTS[pending["name"]], selected_tool=pending["name"], status="needs_approval",
                          pending_action=pending,
                          reply=f"That approval was for a different action. {_approval_text(pending)}")
    if not approve:
        reject(graph, config)
        return AgentReply(intent=INTENTS[pending["name"]], selected_tool=pending["name"], status="rejected",
                          reply="Okay, I won't do that.")
    graph.update_state(config, {"approved": True}, as_node="agent")
    return _run(graph, None, config)
