"""The agent graph (Day 9).

    START -> begin -> input_guard -> agent -> END                 final answer
                      input_guard -> END                          message blocked
                      agent -> tool_guard -> approval -> tools -> agent
                               tool_guard -> agent                call refused
                                             approval -> END      waiting for a human
                      agent -> error -> END      model failed, empty reply or step limit

A new user message starts at begin. An approval resumes at tool_guard, so the
call is validated again just before it runs.
"""
import logging
import uuid

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from app import tracing
from app.guardrails import check_call, check_input
from app.llm import get_llm
from app.prompts import load_system_prompt
from app.retry import call_with_retry
from app.state import AgentState, TurnError
from app.tools import NEEDS_APPROVAL, TOOLS

log = logging.getLogger(__name__)
MAX_STEPS = 6  # model calls per user turn
MAX_HISTORY_TURNS = 20  # older turns stay saved but are not sent to the model
ERROR_REPLIES: dict[TurnError, str] = {
    "model": "I couldn't reach the language model. Check any action's result before retrying.",
    "empty_reply": "The model gave no answer. Please rephrase.",
    "step_limit": "I stopped after too many steps. Check any action's result, then ask something more specific.",
}


def _tool_error(e: Exception) -> str:
    # Type only: exception text can contain paths or record data.
    log.warning("Tool failed: %s", type(e).__name__)
    return "Tool error: the call did not complete and its outcome is unknown. Check the records before trying again."


def _refuse(calls, reason: str) -> list[ToolMessage]:
    return [ToolMessage(content=reason, tool_call_id=c["id"], name=c["name"]) for c in calls]


def reject(graph, config) -> bool:
    """Cancel the waiting action so it can never run later. False if nothing was waiting."""
    state = graph.get_state(config).values
    if not state.get("pending_action"):
        return False
    refused = _refuse(state["messages"][-1].tool_calls, "Rejected by a human. Not executed.")
    graph.update_state(config, {"messages": refused, "pending_action": None, "approved": False}, as_node="tools")
    return True


def _recent(messages):
    """The last few turns, always starting at a user message so tool calls stay paired."""
    starts = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    return messages[starts[-MAX_HISTORY_TURNS]:] if len(starts) > MAX_HISTORY_TURNS else messages


def build_graph(llm=None, checkpointer=None):
    llm_used = llm or get_llm()
    model = llm_used.bind_tools(TOOLS)

    def begin(state: AgentState):
        """Reset per-turn state and close any tool call left unanswered."""
        update = {"steps": 0, "error": None, "approved": False, "pending_action": None}
        messages = state["messages"]
        new = messages[-1]
        previous = messages[-2] if len(messages) > 1 else None
        if isinstance(new, HumanMessage) and isinstance(previous, AIMessage) and previous.tool_calls:
            # The answer to a call must come straight after it, so move the new message behind it.
            # After a crash the tool may already have run, so don't claim it did not.
            cancelled = _refuse(previous.tool_calls, "Cancelled: no result was recorded. Check the records.")
            update["messages"] = [RemoveMessage(id=new.id), *cancelled,
                                  new.model_copy(update={"id": str(uuid.uuid4())})]
        return update

    def agent(state: AgentState):
        steps = state.get("steps", 0) + 1
        try:
            prompt = [SystemMessage(content=load_system_prompt()), *_recent(state["messages"])]
            with tracing.span("llm", "generation", step=steps, model=type(llm_used).__name__):
                reply = call_with_retry(lambda: model.invoke(prompt))
        except Exception as error:
            log.error("LLM call failed: %s", type(error).__name__)
            return {"steps": steps, "error": "model"}
        if not reply.tool_calls and not str(reply.text).strip():
            return {"steps": steps, "error": "empty_reply"}
        if reply.tool_calls and steps >= MAX_STEPS:
            return {"steps": steps, "error": "step_limit", "messages": [reply]}
        return {"steps": steps, "messages": [reply]}

    def after_agent(state: AgentState):
        if state.get("error"):
            return "error"
        return "tool_guard" if state["messages"][-1].tool_calls else END

    def fail(state: AgentState):
        last = state["messages"][-1]
        refused = _refuse(last.tool_calls, "Step limit reached. Not executed.") \
            if isinstance(last, AIMessage) and last.tool_calls else []
        return {"messages": [*refused, AIMessage(content=ERROR_REPLIES[state["error"]])],
                "pending_action": None, "approved": False}

    def input_guard(state: AgentState):
        message = state["messages"][-1]
        reason = check_input(str(message.text)) if isinstance(message, HumanMessage) else None
        if not reason:
            return {}
        # Same id, so the blocked text is replaced and the model never sees it, now or later.
        return {"error": "blocked_input", "messages": [
            HumanMessage(content="[message blocked by guardrail]", id=message.id),
            AIMessage(content=f"I can't process that: {reason}.")]}

    def after_input(state: AgentState):
        return END if state.get("error") else "agent"

    def tool_guard(state: AgentState):
        calls = state["messages"][-1].tool_calls
        reasons = [check(c) for c in calls]
        if len(calls) > 1 and any(c["name"] in NEEDS_APPROVAL for c in calls):
            # One approval must cover exactly one call, so refuse the whole batch.
            reasons = ["call an action that needs approval on its own, one at a time"] * len(calls)
        if not any(reasons):
            return {}
        refused = [ToolMessage(content=f"Not executed: {r or 'another call in this batch was invalid'}.",
                               tool_call_id=c["id"], name=c["name"], status="error")
                   for c, r in zip(calls, reasons, strict=True)]
        return {"messages": refused, "pending_action": None, "approved": False}

    def check(call) -> str | None:
        try:
            return check_call(call["name"], call["args"])
        except Exception:
            log.error("Guardrail check failed for %s", call["name"], exc_info=True)
            return "the call could not be checked"

    def after_tool_guard(state: AgentState):
        return "agent" if isinstance(state["messages"][-1], ToolMessage) else "approval"

    def approval(state: AgentState):
        risky = [c for c in state["messages"][-1].tool_calls if c["name"] in NEEDS_APPROVAL]
        if not risky:
            return {"pending_action": None, "approved": False}
        # "approved" only counts for the exact call that was shown to the person.
        shown = state.get("pending_action")
        if state.get("approved") and shown and shown["id"] == risky[0]["id"] and shown["args"] == risky[0]["args"]:
            return {"pending_action": None, "approved": False}
        return {"pending_action": risky[0], "approved": False}

    def after_approval(state: AgentState):
        return END if state.get("pending_action") else "tools"

    g = StateGraph(AgentState)
    g.add_node("begin", begin)
    g.add_node("input_guard", input_guard)
    g.add_node("agent", agent)
    g.add_node("tool_guard", tool_guard)
    g.add_node("error", fail)
    g.add_node("approval", approval)
    g.add_node("tools", ToolNode(TOOLS, handle_tool_errors=_tool_error))
    g.add_edge(START, "begin")
    g.add_edge("begin", "input_guard")
    g.add_conditional_edges("input_guard", after_input, ["agent", END])
    g.add_edge("error", END)
    g.add_conditional_edges("agent", after_agent, ["tool_guard", "error", END])
    g.add_conditional_edges("tool_guard", after_tool_guard, ["approval", "agent"])
    g.add_conditional_edges("approval", after_approval, ["tools", END])
    g.add_edge("tools", "agent")
    compiled = g.compile(checkpointer=checkpointer or MemorySaver())
    # Backstop only: MAX_STEPS ends a turn well before this.
    return compiled.with_config(recursion_limit=6 * MAX_STEPS)


if __name__ == "__main__":
    from dotenv import load_dotenv

    from app.memory import sqlite_memory
    from app.service import ask, decide

    load_dotenv()
    graph = build_graph(checkpointer=sqlite_memory())
    print("Type a message (Ctrl+C to stop).")
    while True:
        out = ask(graph, "cli", input("> "))
        while out.pending_action:
            print(out.reply)
            out = decide(graph, "cli", input("Approve? (y/n) ").strip().lower() == "y")
        print(out.reply)
