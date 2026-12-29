"""The agent graph (Day 9).

    START -> begin -> agent -> END                      final answer
                      agent -> approval -> tools -> agent
                               approval -> END          waiting for a human
                               approval -> agent        call refused
                      agent -> error -> END             model failed, empty reply or step limit

A new user message starts at begin. An approval resumes at approval.
"""
import logging
import uuid

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from app.llm import get_llm
from app.prompts import load_system_prompt
from app.state import AgentState, TurnError
from app.tools import NEEDS_APPROVAL, TOOLS

log = logging.getLogger(__name__)
TOOLS_BY_NAME = {t.name: t for t in TOOLS}
MAX_STEPS = 6  # model calls per user turn
MAX_HISTORY_TURNS = 20  # older turns stay saved but are not sent to the model
ERROR_REPLIES: dict[TurnError, str] = {
    "model": "I couldn't reach the language model. Check any action's result before retrying.",
    "empty_reply": "The model gave no answer. Please rephrase.",
    "step_limit": "I stopped after too many steps. Check any action's result, then ask something more specific.",
}


def _tool_error(e: Exception) -> str:
    log.warning("Tool failed: %r", e)
    return "Tool error: the call failed or had missing or invalid arguments. Check the details with the user."


def _invalid_args(call: dict) -> bool:
    try:
        TOOLS_BY_NAME[call["name"]].args_schema.model_validate(call["args"])
    except ValueError:
        return True
    return False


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
    model = (llm or get_llm()).bind_tools(TOOLS)

    def begin(state: AgentState):
        """Reset per-turn state and close any tool call left unanswered."""
        update = {"steps": 0, "error": None, "approved": False, "pending_action": None}
        messages = state["messages"]
        new = messages[-1]
        previous = messages[-2] if len(messages) > 1 else None
        if isinstance(new, HumanMessage) and isinstance(previous, AIMessage) and previous.tool_calls:
            # The answer to a call must come straight after it, so move the new message behind it.
            cancelled = _refuse(previous.tool_calls, "Cancelled: a new message arrived. Not executed.")
            update["messages"] = [RemoveMessage(id=new.id), *cancelled,
                                  new.model_copy(update={"id": str(uuid.uuid4())})]
        return update

    def agent(state: AgentState):
        steps = state.get("steps", 0) + 1
        try:
            reply = model.invoke([SystemMessage(content=load_system_prompt()), *_recent(state["messages"])])
        except Exception:
            log.exception("LLM call failed")
            return {"steps": steps, "error": "model"}
        if not reply.tool_calls and not str(reply.text).strip():
            return {"steps": steps, "error": "empty_reply"}
        if reply.tool_calls and steps >= MAX_STEPS:
            return {"steps": steps, "error": "step_limit", "messages": [reply]}
        return {"steps": steps, "messages": [reply]}

    def after_agent(state: AgentState):
        if state.get("error"):
            return "error"
        return "approval" if state["messages"][-1].tool_calls else END

    def fail(state: AgentState):
        last = state["messages"][-1]
        refused = _refuse(last.tool_calls, "Step limit reached. Not executed.") \
            if isinstance(last, AIMessage) and last.tool_calls else []
        return {"messages": [*refused, AIMessage(content=ERROR_REPLIES[state["error"]])],
                "pending_action": None, "approved": False}

    def approval(state: AgentState):
        calls = state["messages"][-1].tool_calls
        risky = [c for c in calls if c["name"] in NEEDS_APPROVAL]
        if risky and len(calls) > 1:
            # One approval must cover exactly one call, so refuse the whole batch.
            refused = _refuse(calls, "Not executed. Call an action that needs approval on its own, one at a time.")
            for message in refused:
                message.status = "error"
            return {"messages": refused, "pending_action": None, "approved": False}
        if risky and _invalid_args(risky[0]):
            # Don't ask a person to approve a call that cannot run.
            refused = [ToolMessage(content="Missing or invalid arguments. Not executed.", tool_call_id=c["id"],
                                   name=c["name"], status="error") for c in calls]
            return {"messages": refused, "pending_action": None, "approved": False}
        if risky and not state.get("approved"):
            return {"pending_action": risky[0]}
        return {"pending_action": None, "approved": False}

    def after_approval(state: AgentState):
        if isinstance(state["messages"][-1], ToolMessage):
            return "agent"
        return END if state.get("pending_action") else "tools"

    g = StateGraph(AgentState)
    g.add_node("begin", begin)
    g.add_node("agent", agent)
    g.add_node("error", fail)
    g.add_node("approval", approval)
    g.add_node("tools", ToolNode(TOOLS, handle_tool_errors=_tool_error))
    g.add_edge(START, "begin")
    g.add_edge("begin", "agent")
    g.add_edge("error", END)
    g.add_conditional_edges("agent", after_agent, ["approval", "error", END])
    g.add_conditional_edges("approval", after_approval, ["tools", "agent", END])
    g.add_edge("tools", "agent")
    compiled = g.compile(checkpointer=checkpointer or MemorySaver())
    # Backstop only: MAX_STEPS ends a turn well before this.
    return compiled.with_config(recursion_limit=4 * MAX_STEPS)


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
