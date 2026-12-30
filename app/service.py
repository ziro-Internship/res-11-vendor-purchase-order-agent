"""One entry point for a chat turn and for an approval, returning AgentReply."""
import json
import logging
import threading
from collections import defaultdict

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app import tracing
from app.graph import reject
from app.schemas import INTENTS, AgentReply
from app.tools import store
from app.tools.purchasing import plan_po
from app.tools.store import rupees

log = logging.getLogger(__name__)
REJECTED = "Rejected by a human. Not executed."
# One turn at a time per chat, so two approvals cannot run the same action twice.
_LOCKS: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)


def _config(thread_id: str) -> dict:
    config = {"configurable": {"thread_id": thread_id}}
    if tracing.get_client():
        config["callbacks"] = [tracing.Tracer()]
    return config


def _status(message: ToolMessage) -> str:
    if message.content == REJECTED:
        return "rejected"
    if message.status == "error":
        return "error"
    try:
        data = json.loads(message.content)
    except (TypeError, ValueError):
        return "error"
    if not isinstance(data, dict) or not ("ok" in data or "found" in data) or data.get("ok") is False:
        return "error"
    return "not_found" if data.get("found") is False else "success"


def _sources(results: list[ToolMessage]) -> list[dict]:
    """Passages retrieved this turn, taken from tool results so citations cannot be invented."""
    found = {}
    for m in results:
        if m.name == "search_documents" and _status(m) == "success":
            hits = json.loads(m.content).get("results")
            for hit in hits if isinstance(hits, list) else []:
                if isinstance(hit, dict) and isinstance(hit.get("source"), str) and isinstance(hit.get("text"), str):
                    found[hit["source"]] = {"source": hit["source"], "text": hit["text"]}
    return list(found.values())


def _approval_text(call: dict) -> str:
    """What the person is being asked to approve. Falls back to the raw call if records are unreadable."""
    try:
        args = call["args"]
        if call["name"] == "create_purchase_order":
            order, problem = plan_po(args["reorder_id"])
            if problem:
                raise ValueError(problem)
            vendor = store.find("vendors", "vendor_id", order["vendor_id"])
            item = store.find("items", "item_id", order["item_id"])
            need_by = store.find("reorders", "reorder_id", order["reorder_id"])["need_by"]
            late = f" Warning: the need-by date {need_by} has passed." if need_by < order["po_date"] else ""
            detail = (f"create a PO for {order['reorder_id']}: {order['qty']} x {item['name']} from {vendor['name']} "
                      f"({vendor['vendor_id']}), total {rupees(order['total_paise'])} including GST.{late}")
            return f"Approval needed: {detail} Nothing has been executed."
        if call["name"] == "execute_payment":
            inv = store.find("invoices", "invoice_id", args["invoice_id"])
            vendor = store.find("vendors", "vendor_id", inv["vendor_id"])
            detail = (f"pay invoice {inv['invoice_id']} for {inv['po_id']} to {vendor['name']} "
                      f"({vendor['vendor_id']}), {rupees(args['amount_paise'])} (mock)")
        else:
            detail = f"send to vendor {args['vendor_id']} (mock): {args['text']}"
    except Exception as error:
        log.warning("Could not describe pending action: %s", type(error).__name__)
        return "A pending action could not be checked against the records. Reject it. Nothing has been executed."
    return f"Approval needed: {detail}. Nothing has been executed."


def _held(pending: dict, reply: str) -> AgentReply:
    """The action is still waiting for a decision."""
    return AgentReply(intent=INTENTS.get(pending["name"], "none"), selected_tool=pending["name"],
                      status="needs_approval", pending_action=pending, reply=reply)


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


def _failed(graph, config) -> AgentReply:
    """Turn any unexpected failure into a safe reply."""
    try:
        state = graph.get_state(config).values
        last = (state.get("messages") or [None])[-1]
        if isinstance(last, AIMessage) and last.tool_calls and not state.get("pending_action"):
            # Never leave a call that could run later.
            refused = [ToolMessage(content="No result recorded.", tool_call_id=c["id"], name=c["name"])
                       for c in last.tool_calls]
            graph.update_state(config, {"messages": refused, "approved": False}, as_node="tools")
    except Exception as error:
        log.error("Could not clean up after a failure: %s", type(error).__name__)
    return AgentReply(intent="none", status="error",
                      reply="Something went wrong. Check the records before trying again.")


def _safely(graph, thread_id: str, turn, *args) -> AgentReply:
    with _LOCKS[thread_id]:
        config = _config(thread_id)
        with tracing.turn(turn.__name__.lstrip("_"), thread_id) as trace:
            try:
                out = turn(graph, config, *args)
            except Exception as error:  # keep provider, database and graph details out of the reply and logs
                log.error("Agent turn failed: %s", type(error).__name__)
                trace["error"] = type(error).__name__
                out = _failed(graph, config)
            trace.update(status=out.status, intent=out.intent, tool=out.selected_tool)
            if out.status == "error":
                trace.setdefault("error", "turn ended with status error")
        return out


def ask(graph, thread_id: str, text: str) -> AgentReply:
    return _safely(graph, thread_id, _ask, text)


def decide(graph, thread_id: str, approve: bool, action_id: str | None = None) -> AgentReply:
    return _safely(graph, thread_id, _decide, approve, action_id)


def _ask(graph, config: dict, text: str) -> AgentReply:
    pending = graph.get_state(config).values.get("pending_action")
    if pending:  # hold the chat until a person decides
        return _held(pending, f"{_approval_text(pending)} Approve or reject it first.")
    return _reply(graph.invoke({"messages": [HumanMessage(content=text)]}, config))


def _decide(graph, config: dict, approve: bool, action_id: str | None) -> AgentReply:
    pending = graph.get_state(config).values.get("pending_action")
    if not pending:
        return AgentReply(intent="none", status="no_action", reply="There is nothing waiting for approval.")
    if action_id is not None and action_id != pending["id"]:
        return _held(pending, f"That approval was for a different action. {_approval_text(pending)}")
    if not approve:
        reject(graph, config)
        return AgentReply(intent=INTENTS.get(pending["name"], "none"), selected_tool=pending["name"],
                          status="rejected", reply="Okay, I won't do that.")
    graph.update_state(config, {"approved": True}, as_node="agent")
    return _reply(graph.invoke(None, config))
