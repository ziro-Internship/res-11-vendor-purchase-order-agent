"""The agent graph (Days 5, 9-11).

    START -> agent -> (tool call?) -> approval -> tools -> agent -> ... -> END

- agent:    the LLM reads the chat and either answers or asks for a tool.
- approval: risky tools (NEEDS_APPROVAL) stop here until state["approved"] is True.
- tools:    runs the tool and gives the result back to the agent.
"""
from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from app.llm import get_llm
from app.state import AgentState
from app.tools import NEEDS_APPROVAL, TOOLS

SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "system.md").read_text(encoding="utf-8")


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


def build_graph(llm=None, checkpointer=None):
    model = (llm or get_llm()).bind_tools(TOOLS)

    def agent(state: AgentState):
        reply = model.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    def after_agent(state: AgentState):
        last = state["messages"][-1]
        return "approval" if isinstance(last, AIMessage) and last.tool_calls else END

    def approval(state: AgentState):
        calls = state["messages"][-1].tool_calls
        risky = [c for c in calls if c["name"] in NEEDS_APPROVAL]
        if risky and len(calls) > 1:
            # One approval must cover exactly one call, so refuse the whole batch.
            refused = _refuse(calls, "Not executed. Call an action that needs approval on its own, one at a time.")
            return {"messages": refused, "pending_action": None, "approved": False}
        if risky and not state.get("approved"):
            return {"pending_action": risky[0]}
        return {"pending_action": None, "approved": False}

    def after_approval(state: AgentState):
        if isinstance(state["messages"][-1], ToolMessage):
            return "agent"
        return END if state.get("pending_action") else "tools"

    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("approval", approval)
    g.add_node("tools", ToolNode(TOOLS))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", after_agent, ["approval", END])
    g.add_conditional_edges("approval", after_approval, ["tools", "agent", END])
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer or MemorySaver())


if __name__ == "__main__":
    from dotenv import load_dotenv
    from langchain_core.messages import HumanMessage

    load_dotenv()
    graph = build_graph()
    config = {"configurable": {"thread_id": "cli"}}
    print("Type a message (Ctrl+C to stop).")
    while True:
        out = graph.invoke({"messages": [HumanMessage(content=input("> "))]}, config)
        if out.get("pending_action"):
            print(f"Needs your approval: {out['pending_action']}")
            if input("Approve? (y/n) ").strip().lower() == "y":
                graph.update_state(config, {"approved": True}, as_node="agent")
                out = graph.invoke(None, config)
            else:
                reject(graph, config)
                print("Okay, cancelled.")
                continue
        print(out["messages"][-1].content)
