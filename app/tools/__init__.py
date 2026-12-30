"""Your agent's tools (Days 6-7). Add each new tool to TOOLS."""
from app.tools.calendar import create_delivery_event, search_delivery_events
from app.tools.documents import delivery_report, generate_po_document, invoice_summary
from app.tools.knowledge import search_documents
from app.tools.messaging import send_message
from app.tools.payments import execute_payment
from app.tools.procurement import LOOKUP_TOOLS
from app.tools.purchasing import create_purchase_order

TOOLS = [*LOOKUP_TOOLS, create_purchase_order, send_message, execute_payment, create_delivery_event, search_delivery_events,
         generate_po_document, invoice_summary, delivery_report, search_documents]

# Tools that change something in the real world need a human "yes" first (Day 11).
NEEDS_APPROVAL = {"create_purchase_order", "send_message", "execute_payment"}
