"""Mock payments: records to runtime/payments/, moves no money.

Human approval is enforced by the graph (NEEDS_APPROVAL), not inside the tool.
"""
import json

from langchain_core.tools import tool

from app.tools import store


def _problem(inv: dict, amount_paise: int) -> str | None:
    po = store.find("purchase_orders", "po_id", inv["po_id"])
    if not po:
        return "Purchase order not found"
    vendor = store.find("vendors", "vendor_id", inv["vendor_id"])
    if not vendor or not vendor["approved"] or inv["vendor_id"] != po["vendor_id"]:
        return "Vendor is not approved or does not match the PO"
    delivery = store.find("deliveries", "po_id", inv["po_id"])
    if not delivery:
        return "No delivery recorded"
    if inv["unit_price_paise"] != po["unit_price_paise"]:
        return "Held: invoice price differs from the PO"
    if inv["qty"] > po["qty"] or inv["qty"] > delivery["received_qty"]:
        return "Held: billed quantity exceeds ordered or received quantity"
    subtotal = po["qty"] * po["unit_price_paise"]
    gst = (subtotal * po["gst_rate_pct"] + 50) // 100
    if inv["qty"] != po["qty"] or inv["gst_paise"] != gst or inv["total_paise"] != subtotal + gst:
        return "Held: invoice quantity, GST or total is wrong"
    copies = [i["invoice_id"] for i in store.procurement._load("invoices")
              if (i["vendor_id"], i["invoice_no"]) == (inv["vendor_id"], inv["invoice_no"])]
    if inv["invoice_id"] != min(copies):
        return f"Held: duplicate of invoice {min(copies)}"
    if amount_paise != inv["total_paise"]:
        return f"Amount does not match the invoice total of {inv['total_paise']} paise"
    return None


def check_payment(invoice_id: str, amount_paise: int) -> str | None:
    """Why this payment cannot be made right now, or None. All sums are done here in Python."""
    inv = store.find("invoices", "invoice_id", invoice_id)
    if not inv:
        return "Unknown invoice ID"
    if (store.RUNTIME_DIR / "payments" / f"{inv['po_id']}.json").exists():
        return f"Duplicate blocked: {inv['po_id']} is already paid"
    return _problem(inv, amount_paise)


@tool
def execute_payment(invoice_id: str, amount_paise: int) -> str:
    """Pay an invoice (mock). amount_paise must equal the invoice total. Needs human approval."""
    problem = check_payment(invoice_id, amount_paise)  # checked again at execution time
    if problem:
        return store.fail(problem)
    inv = store.find("invoices", "invoice_id", invoice_id)
    folder = store.RUNTIME_DIR / "payments"
    folder.mkdir(parents=True, exist_ok=True)
    record = {"invoice_id": inv["invoice_id"], "po_id": inv["po_id"], "amount_paise": amount_paise}
    try:
        # "x" fails if the file exists: at most one payment per PO, even across processes.
        with open(folder / f"{inv['po_id']}.json", "x", encoding="utf-8") as f:
            json.dump(record, f)
    except FileExistsError:
        return store.fail(f"Duplicate blocked: {inv['po_id']} is already paid")
    return store.ok(mock=True, payment=record)
