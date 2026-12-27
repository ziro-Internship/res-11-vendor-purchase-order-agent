"""Plain-text documents built only from stored records."""
from langchain_core.tools import tool

from app.tools import store
from app.tools.store import rupees


@tool
def generate_po_document(po_id: str) -> str:
    """Create the purchase order document for a PO ID."""
    po = store.find("purchase_orders", "po_id", po_id)
    if not po:
        return store.fail("Unknown PO ID")
    v = store.find("vendors", "vendor_id", po["vendor_id"])
    item = store.find("items", "item_id", po["item_id"])
    return store.ok(document="\n".join([
        f"PURCHASE ORDER {po['po_id']} (synthetic data)", f"Date: {po['po_date']}",
        f"Vendor: {v['name']} ({v['vendor_id']}), GSTIN {v['gstin']}",
        f"Item: {item['name']} | {po['qty']} {item['unit']} x {rupees(po['unit_price_paise'])}",
        f"Subtotal: {rupees(po['subtotal_paise'])}",
        f"{po['tax_type']} @ {po['gst_rate_pct']}%: {rupees(po['gst_paise'])}",
        f"Total: {rupees(po['total_paise'])}"]))


@tool
def invoice_summary(invoice_id: str) -> str:
    """Summarise one invoice by invoice ID."""
    inv = store.find("invoices", "invoice_id", invoice_id)
    if not inv:
        return store.fail("Unknown invoice ID")
    return store.ok(document="\n".join([
        f"INVOICE {inv['invoice_id']} (bill no. {inv['invoice_no']})", f"Date: {inv['invoice_date']}",
        f"Vendor: {inv['vendor_id']} | PO: {inv['po_id']}",
        f"Quantity: {inv['qty']} x {rupees(inv['unit_price_paise'])}",
        f"GST: {rupees(inv['gst_paise'])}", f"Total: {rupees(inv['total_paise'])}"]))


@tool
def delivery_report(po_id: str) -> str:
    """Compare ordered and received quantity for a PO ID."""
    po = store.find("purchase_orders", "po_id", po_id)
    if not po:
        return store.fail("Unknown PO ID")
    d = store.find("deliveries", "po_id", po["po_id"])
    received = d["received_qty"] if d else 0
    short = po["qty"] - received
    status = "Not received" if not d else "Short" if short > 0 else "Over" if short < 0 else "Complete"
    return store.ok(document="\n".join([
        f"DELIVERY REPORT {po['po_id']}", f"Ordered: {po['qty']}", f"Received: {received}",
        f"Received on: {d['received_on'] if d else '-'}", f"Difference: {received - po['qty']}", f"Status: {status}"]))
