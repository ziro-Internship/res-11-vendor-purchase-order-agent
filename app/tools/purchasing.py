"""Day 14: create a purchase order from an approved reorder. Needs human approval.

Vendor, quantity and price all come from stored records, never from the model.
"""
from datetime import date

from langchain_core.tools import tool

from app.tools import store

HOME_STATE = "36"  # Telangana


def today() -> date:
    return date.today()


def plan_po(reorder_id: str) -> tuple[dict | None, str | None]:
    """(order, None) if it can be raised now, else (None, reason)."""
    reorder = store.find("reorders", "reorder_id", reorder_id)
    if not reorder:
        return None, "Unknown reorder ID"
    existing = store.find("purchase_orders", "reorder_id", reorder["reorder_id"])
    if existing:
        return None, f"Duplicate blocked: {reorder['reorder_id']} already has {existing['po_id']}"
    if reorder["status"] != "open":
        return None, f"{reorder['reorder_id']} is already marked {reorder['status']}"
    vendors = {v["vendor_id"]: v for v in store.rows("vendors") if v["approved"]}
    quotes = [q for q in store.rows("quotes")
              if q["item_id"] == reorder["item_id"] and q["vendor_id"] in vendors
              and q["available_qty"] >= reorder["qty"] and q["valid_until"] >= today().isoformat()]
    if not quotes:
        return None, "No approved vendor has a valid quote with enough stock"
    quote = min(quotes, key=lambda q: (q["unit_price_paise"], q["lead_days"], q["vendor_id"]))
    item = store.find("items", "item_id", reorder["item_id"])
    subtotal = reorder["qty"] * quote["unit_price_paise"]
    gst = (subtotal * item["gst_rate_pct"] + 50) // 100
    return {
        "reorder_id": reorder["reorder_id"], "vendor_id": quote["vendor_id"], "item_id": item["item_id"],
        "qty": reorder["qty"], "unit_price_paise": quote["unit_price_paise"], "gst_rate_pct": item["gst_rate_pct"],
        "subtotal_paise": subtotal, "gst_paise": gst, "total_paise": subtotal + gst,
        "tax_type": "CGST+SGST" if vendors[quote["vendor_id"]]["state_code"] == HOME_STATE else "IGST",
        "po_date": today().isoformat(),
    }, None


@tool
def create_purchase_order(reorder_id: str) -> str:
    """Create a PO for an open reorder (e.g. R0081) from the cheapest valid quote. Needs human approval."""
    with store.LOCK:
        order, problem = plan_po(reorder_id)
        if problem:
            return store.fail(problem)
        po = {"po_id": f"PO{len(store.rows('purchase_orders')) + 1:04d}", **order}
        store.create_once("pos", po["reorder_id"], po)
    return store.ok(mock=True, purchase_order=po, note="Saved locally. It has not been sent to the vendor.")
