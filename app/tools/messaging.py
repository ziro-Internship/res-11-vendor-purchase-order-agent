"""Mock vendor messaging: writes to runtime/outbox.json, sends nothing."""
from langchain_core.tools import tool

from app.tools import store


@tool
def send_message(vendor_id: str, text: str) -> str:
    """Send a message to a vendor (mock). Needs human approval."""
    vendor = store.find("vendors", "vendor_id", vendor_id)
    if not vendor:
        return store.fail("Unknown vendor ID")
    if not text.strip():
        return store.fail("Message is empty")
    with store.LOCK:
        store.append("outbox", {"vendor_id": vendor["vendor_id"], "to": vendor["email"], "text": text.strip()})
    return store.ok(mock=True, note=f"(demo) message recorded for {vendor['vendor_id']}; nothing was sent")
