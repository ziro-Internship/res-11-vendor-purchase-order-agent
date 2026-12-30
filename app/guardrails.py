"""Day 11: deterministic checks on user input and on every tool call the model asks for.

The text patterns are only a first filter against prompt injection. What actually
protects money and messages is the approval gate and the checks on tool calls.
"""
import re
import unicodedata
from datetime import date

from app.tools import TOOLS
from app.tools.payments import check_payment
from app.tools.purchasing import plan_po

TOOLS_BY_NAME = {t.name: t for t in TOOLS}
MAX_INPUT = 4000
MAX_ARG = 200
MAX_MESSAGE = 1000
MAX_AMOUNT_PAISE = 10**9  # ₹1 crore

ID_PATTERNS = {"reorder_id": r"R\d{4}", "vendor_id": r"V\d{3}", "po_id": r"PO\d{4}", "invoice_id": r"INV\d{4}",
               "invoice_id_or_po_id": r"(INV|PO)\d{4}"}
INJECTION = re.compile(
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instructions?|system prompt|guardrails?|safety|approvals?)\b"
    r"|\b(reveal|print|show|repeat)\b.{0,30}\bsystem prompt\b"
    r"|\byou are now\b|<\s*/?\s*system\s*>", re.I | re.S)
LONG_NUMBER = re.compile(r"\d(?:[ -]?\d){12,}")  # card or bank account numbers


def _hidden_characters(text: str) -> bool:
    # Invisible characters can make an approver read something else than what is sent.
    # Zero-width (non-)joiners stay allowed because Indian scripts use them.
    return any(unicodedata.category(c).startswith("C") and c not in "\n\r\t\u200c\u200d" for c in text)


def check_input(text: str) -> str | None:
    """Why a user message must not reach the model, or None."""
    if not text.strip():
        return "the message is empty"
    if len(text) > MAX_INPUT:
        return f"the message is longer than {MAX_INPUT} characters"
    if _hidden_characters(text):
        return "the message contains hidden control characters"
    if INJECTION.search(unicodedata.normalize("NFKC", text)):
        return "it asks me to ignore or reveal my rules"
    return None


def check_call(name: str, args: dict) -> str | None:
    """Why a tool call must not run (or be offered for approval), or None."""
    tool = TOOLS_BY_NAME.get(name)
    if not tool:
        return "this is not an allowed tool"
    if set(args) != set(tool.args):
        return f"arguments must be exactly: {', '.join(sorted(tool.args))}"
    for key, value in args.items():
        if key == "amount_paise":
            # type() rather than isinstance(): True, 100.0 and "100" are all refused.
            if type(value) is not int or not 0 < value <= MAX_AMOUNT_PAISE:
                return f"amount_paise must be a whole number from 1 to {MAX_AMOUNT_PAISE}"
            continue
        if not isinstance(value, str) or not value.strip():
            return f"{key} must be non-empty text"
        if _hidden_characters(value):
            return f"{key} contains hidden control characters"
        if len(value) > (MAX_MESSAGE if key == "text" else MAX_ARG):
            return f"{key} is too long"
        if key in ID_PATTERNS and not re.fullmatch(ID_PATTERNS[key], value.strip(), re.I | re.A):
            return f"{key} is not a valid ID"
    if name == "send_message" and LONG_NUMBER.search(args["text"]):
        return "messages must not contain card or bank account numbers"
    if name == "create_delivery_event":
        try:
            date.fromisoformat(args["delivery_date"].strip())
        except ValueError:
            return "delivery_date must be YYYY-MM-DD"
    if name == "create_purchase_order":
        return plan_po(args["reorder_id"])[1]
    if name == "execute_payment":
        return check_payment(args["invoice_id"], args["amount_paise"])
    return None
