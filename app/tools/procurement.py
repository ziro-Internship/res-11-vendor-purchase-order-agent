"""Day 6: read-only lookup and search tools over the synthetic data in data/.

Every tool returns JSON: {"found": bool, "count": int, "results": [...]}.
`count` is the total number of matches; `results` holds at most MAX_RESULTS.
Money fields are integer paise (100 paise = 1 rupee).
"""
import json
from pathlib import Path

from langchain_core.tools import tool

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MAX_RESULTS = 10


def _load(table: str) -> list[dict]:
    # A missing or broken file raises, so it is never mistaken for "no records".
    return json.loads((DATA_DIR / f"{table}.json").read_text(encoding="utf-8"))


def _reply(rows: list[dict]) -> str:
    return json.dumps({"found": bool(rows), "count": len(rows), "results": rows[:MAX_RESULTS]}, ensure_ascii=False)


def _match(table: str, value: str, *fields: str) -> str:
    """Exact, case-insensitive match of value against any of the fields."""
    from app.tools import store  # imported here because store imports this module

    v = value.strip().casefold()
    return _reply([r for r in store.rows(table) if v and any(r[f].casefold() == v for f in fields)])


def _search(table: str, query: str) -> str:
    q = query.strip().casefold()
    return _reply([r for r in _load(table) if q and q in r["name"].casefold()])


@tool
def lookup_vendor(id_or_name: str) -> str:
    """Get a vendor by exact vendor ID (e.g. V001) or exact full name. Check `approved` before ordering."""
    return _match("vendors", id_or_name, "vendor_id", "name")


@tool
def lookup_item(id_or_name: str) -> str:
    """Get an item by exact item ID (e.g. I001) or exact full name."""
    return _match("items", id_or_name, "item_id", "name")


@tool
def search_vendors(query: str) -> str:
    """Find vendors whose name contains the text. Includes unapproved vendors; check `approved`."""
    return _search("vendors", query)


@tool
def search_items(query: str) -> str:
    """Find items whose name contains the text."""
    return _search("items", query)


@tool
def lookup_purchase_order(po_id: str) -> str:
    """Get a purchase order by PO ID (e.g. PO0001). Money is in paise."""
    return _match("purchase_orders", po_id, "po_id")


@tool
def lookup_invoices(invoice_id_or_po_id: str) -> str:
    """Get invoices by invoice ID (e.g. INV0001) or all invoices for a PO ID (e.g. PO0001). Money is in paise."""
    return _match("invoices", invoice_id_or_po_id, "invoice_id", "po_id")


LOOKUP_TOOLS = [lookup_vendor, lookup_item, search_vendors, search_items, lookup_purchase_order, lookup_invoices]
