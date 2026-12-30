"""Picks the language model (Day 8).

With LLM_MODEL set (see .env.example) the real model is used. Without it, OfflineLLM runs:
a tiny rule-based stand-in so the graph, tests and evals work with no API key.
"""
import os
import re
import uuid

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage


class OfflineLLM:
    """Rule-based stand-in for an LLM. Good enough to test the wiring, not to ship."""

    def bind_tools(self, _tools):
        return self

    def invoke(self, messages: list[BaseMessage]) -> AIMessage:
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return AIMessage(content=f"Here is what I found: {last.content}")
        text = last.content if isinstance(last, HumanMessage) else ""
        text = text if isinstance(text, str) else str(text)
        order = re.search(r"\b(?:create|raise|make)\b.*\b(?:po|purchase order)\b.*?\b(R\d+)\b", text, re.I)
        if order:
            return _call("create_purchase_order", {"reorder_id": order.group(1)})
        paid = re.search(r"\bpay\s+(INV\d+)\s+(\d+)", text, re.I)
        if paid:
            return _call("execute_payment", {"invoice_id": paid.group(1), "amount_paise": int(paid.group(2))})
        sent = re.search(r"(?:send|message)\s+(V\d+)\s*[:,-]\s*(.+)", text, re.I)
        if sent:
            return _call("send_message", {"vendor_id": sent.group(1), "text": sent.group(2).strip()})
        if re.search(r"\b(policy|policies|terms|documentation)\b", text, re.I):
            return _call("search_documents", {"query": text})
        found = re.search(r"(?:find|look ?up|search)\s+(vendor\s+)?(.+)", text, re.I)
        if found:
            tool = "search_vendors" if found.group(1) else "search_items"
            return _call(tool, {"query": found.group(2).strip(" .?!")})
        return AIMessage(content="I can look up items ('find <name>') or vendors ('find vendor <name>'), "
                                 "message a vendor ('send <vendor ID>: <text>') or pay ('pay <invoice ID> <paise>').")


def _call(name: str, args: dict) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}"}])


def get_llm():
    model = os.getenv("LLM_MODEL", "").strip()
    if not model:
        return OfflineLLM()
    from langchain.chat_models import init_chat_model

    # app/retry.py does the retrying. For Gemini 1 means a single attempt; some providers allow one retry.
    return init_chat_model(model, temperature=0, timeout=25, max_retries=1)
