"""Mock delivery calendar, stored in runtime/events.json."""
from datetime import date

from langchain_core.tools import tool

from app.tools import store


@tool
def create_delivery_event(po_id: str, delivery_date: str) -> str:
    """Schedule the vendor delivery for a PO. delivery_date is YYYY-MM-DD."""
    po = store.find("purchase_orders", "po_id", po_id)
    if not po:
        return store.fail("Unknown PO ID")
    try:
        day = date.fromisoformat(delivery_date.strip()).isoformat()
    except ValueError:
        return store.fail("Date must be YYYY-MM-DD")
    if day < po["po_date"]:
        return store.fail("Delivery date is before the PO date")
    event = {"po_id": po["po_id"], "vendor_id": po["vendor_id"], "date": day}
    with store.LOCK:
        for old in store.read("events"):
            if old["po_id"] == event["po_id"]:
                if old["date"] == day:
                    return store.ok(created=False, event=old)
                return store.fail(f"{po['po_id']} is already scheduled for {old['date']}")
        store.append("events", event)
    return store.ok(created=True, event=event)


@tool
def search_delivery_events(query: str) -> str:
    """Find delivery events by PO ID, vendor ID, or date / month prefix (2026-12)."""
    q = query.strip().casefold()
    hits = [e for e in store.read("events")
            if q and (q in (e["po_id"].casefold(), e["vendor_id"].casefold()) or e["date"].startswith(q))]
    return store.ok(count=len(hits), results=sorted(hits, key=lambda e: e["date"])[:10])
