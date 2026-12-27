import json
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.graph import build_graph, reject
from app.tools import store
from app.tools.calendar import create_delivery_event, search_delivery_events
from app.tools.documents import delivery_report, generate_po_document, invoice_summary
from app.tools.messaging import send_message
from app.tools.payments import execute_payment
from app.tools.procurement import _load


def run(tool, **args):
    return json.loads(tool.invoke(args))


def exceptions():
    return {po: kind for po, kind in ((e["po_id"], e["type"]) for e in _load("expected_exceptions"))}


def invoice(kind=None):
    """First invoice of a PO with the given seeded exception (None = clean)."""
    return next(i for i in _load("invoices") if exceptions().get(i["po_id"]) == kind)


def pay(inv):
    return run(execute_payment, invoice_id=inv["invoice_id"], amount_paise=inv["total_paise"])


def paid_files(runtime_dir):
    return list(runtime_dir.glob("payments/*.json"))


def test_message_is_recorded_not_sent(runtime_dir):
    assert run(send_message, vendor_id="v001", text="Hello")["mock"]
    assert store.read("outbox")[0]["to"] == "v001@example.com"


def test_message_rejects_bad_input(runtime_dir):
    assert not run(send_message, vendor_id="V999", text="Hi")["ok"]
    assert not run(send_message, vendor_id="V001", text=" ")["ok"]
    assert store.read("outbox") == []


def test_clean_invoice_paid_once(runtime_dir):
    inv = invoice()
    assert pay(inv)["ok"]
    assert "Duplicate" in pay(inv)["error"]
    assert len(paid_files(runtime_dir)) == 1


def test_concurrent_payments_record_one(runtime_dir):
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: pay(invoice()), range(16)))
    assert sum(r["ok"] for r in results) == 1


def test_every_seeded_exception_is_held(runtime_dir):
    for inv in _load("invoices"):
        kind = exceptions().get(inv["po_id"])
        if kind and kind != "duplicate_invoice":
            assert not pay(inv)["ok"], inv["invoice_id"]
    assert paid_files(runtime_dir) == []


def test_duplicate_bill_copy_is_held(runtime_dir):
    first = invoice("duplicate_invoice")
    copy = [i for i in _load("invoices") if i["po_id"] == first["po_id"]][1]
    assert "duplicate" in pay(copy)["error"]
    assert pay(first)["ok"]


def test_wrong_amount_and_unknown_invoice(runtime_dir):
    inv = invoice()
    assert not run(execute_payment, invoice_id=inv["invoice_id"], amount_paise=1)["ok"]
    assert not run(execute_payment, invoice_id="INV9999", amount_paise=1)["ok"]
    assert paid_files(runtime_dir) == []


def test_calendar_create_and_search():
    po = _load("purchase_orders")[0]
    args = {"po_id": po["po_id"], "delivery_date": "2026-12-30"}
    assert run(create_delivery_event, **args)["created"]
    assert run(create_delivery_event, **args)["created"] is False
    assert not run(create_delivery_event, po_id=po["po_id"], delivery_date="2026-12-31")["ok"]
    for q in (po["po_id"], po["vendor_id"], "2026-12"):
        assert run(search_delivery_events, query=q)["count"] == 1
    assert run(search_delivery_events, query="")["count"] == 0


def test_calendar_rejects_bad_input():
    po_id = _load("purchase_orders")[0]["po_id"]
    for args in ((po_id, "soon"), (po_id, "2020-01-01"), ("PO9999", "2026-12-30")):
        assert not run(create_delivery_event, po_id=args[0], delivery_date=args[1])["ok"]


def test_documents():
    po, inv = _load("purchase_orders")[0], _load("invoices")[0]
    doc = run(generate_po_document, po_id=po["po_id"])["document"]
    assert po["po_id"] in doc and store.rupees(po["total_paise"]) in doc
    assert inv["invoice_no"] in run(invoice_summary, invoice_id=inv["invoice_id"])["document"]
    short = next(k for k, v in exceptions().items() if v == "short_delivery")
    assert "Status: Short" in run(delivery_report, po_id=short)["document"]
    for tool, key in ((generate_po_document, "po_id"), (invoice_summary, "invoice_id"), (delivery_report, "po_id")):
        assert not run(tool, **{key: "nope"})["ok"]


def payment_call(inv, call_id):
    return {"name": "execute_payment", "id": call_id,
            "args": {"invoice_id": inv["invoice_id"], "amount_paise": inv["total_paise"]}}


class FakeLLM:
    def __init__(self, *calls):
        self.calls = list(calls)

    def bind_tools(self, _):
        return self

    def invoke(self, messages):
        if messages[-1].type == "tool":
            return AIMessage(content=messages[-1].content)
        return AIMessage(content="", tool_calls=self.calls)


def test_rejected_payment_can_never_run(runtime_dir):
    graph = build_graph(FakeLLM(payment_call(invoice(), "c1")))
    config = {"configurable": {"thread_id": "r"}}
    out = graph.invoke({"messages": [("user", "pay")]}, config)
    assert out["pending_action"]["name"] == "execute_payment" and not paid_files(runtime_dir)
    assert reject(graph, config)
    assert not reject(graph, config)
    assert not graph.get_state(config).values["pending_action"]
    assert paid_files(runtime_dir) == []


def test_batched_payments_are_refused(runtime_dir):
    a, b = [i for i in _load("invoices") if i["po_id"] not in exceptions()][:2]
    graph = build_graph(FakeLLM(payment_call(a, "c1"), payment_call(b, "c2")))
    out = graph.invoke({"messages": [("user", "pay both")]}, {"configurable": {"thread_id": "b"}})
    assert "one at a time" in out["messages"][-1].content
    assert paid_files(runtime_dir) == []


def test_api_approve_flow(runtime_dir):
    from app.api import app

    client = TestClient(app)
    inv = invoice()

    def approve(thread, yes):
        return client.post("/approve", json={"thread_id": thread, "approve": yes}).json()

    def ask(thread):
        msg = f"pay {inv['invoice_id']} {inv['total_paise']}"
        return client.post("/chat", json={"thread_id": thread, "message": msg}).json()

    assert "nothing waiting" in approve("none", True)["reply"]
    ask("no")
    approve("no", False)
    assert "nothing waiting" in approve("no", True)["reply"]
    assert paid_files(runtime_dir) == []
    ask("yes")
    approve("yes", True)
    assert "nothing waiting" in approve("yes", True)["reply"]
    assert len(paid_files(runtime_dir)) == 1
