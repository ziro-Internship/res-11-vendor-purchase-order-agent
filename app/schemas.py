"""Structured output of one agent turn (Day 8).

Built from the graph state, not written by the LLM, so the model cannot claim
that something ran when it did not.
"""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Intent = Literal["lookup", "search", "document", "schedule", "message", "payment", "purchase", "none"]
Status = Literal["success", "error", "not_found", "needs_approval", "rejected", "no_action"]

INTENTS: dict[str, Intent] = {
    "lookup_vendor": "lookup", "lookup_item": "lookup", "lookup_purchase_order": "lookup", "lookup_invoices": "lookup",
    "search_vendors": "search", "search_items": "search", "search_documents": "search",
    "generate_po_document": "document", "invoice_summary": "document", "delivery_report": "document",
    "create_delivery_event": "schedule", "search_delivery_events": "schedule",
    "create_purchase_order": "purchase", "send_message": "message", "execute_payment": "payment",
}


class Source(BaseModel):
    source: str
    text: str


class AgentReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent
    reply: str
    selected_tool: str | None = None
    status: Status
    pending_action: dict[str, Any] | None = None
    sources: list[Source] = []
