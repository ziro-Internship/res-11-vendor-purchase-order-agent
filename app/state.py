"""The agent's state: everything the graph remembers while it works (Day 9)."""
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

TurnError = Literal["model", "empty_reply", "step_limit", "blocked_input"]


class AgentState(TypedDict, total=False):
    # Chat history. add_messages appends new messages instead of replacing the list.
    messages: Annotated[list[AnyMessage], add_messages]
    # A risky tool call waiting for a human "yes": {"name", "args", "id"}.
    pending_action: dict[str, Any] | None
    # Set by a human to let the pending action run. Used once.
    approved: bool
    # Model calls made in the current turn.
    steps: int
    # Why the current turn failed, if it did.
    error: TurnError | None
