import json
from collections import Counter

import pytest
from langchain_core.messages import AIMessage

from app.tools import NEEDS_APPROVAL, TOOLS
from app.tools import procurement as p


def call(t, value):
    return json.loads(t.invoke({t_arg(t): value}))


def t_arg(t):
    return next(iter(t.args))


def table(name):
    return p._load(name)


@pytest.mark.parametrize("tool,name,key", [
    (p.lookup_vendor, "vendors", "vendor_id"),
    (p.lookup_item, "items", "item_id"),
    (p.lookup_purchase_order, "purchase_orders", "po_id"),
    (p.lookup_invoices, "invoices", "invoice_id"),
])
def test_lookup_by_id_ignores_case_and_spaces(tool, name, key):
    row = table(name)[0]
    out = call(tool, f"  {row[key].lower()} ")
    assert out == {"found": True, "count": 1, "results": [row]}


@pytest.mark.parametrize("tool,name", [(p.lookup_vendor, "vendors"), (p.lookup_item, "items")])
def test_lookup_by_exact_name(tool, name):
    row = table(name)[0]
    assert row in call(tool, row["name"].upper())["results"]


def test_invoices_by_po_include_duplicates():
    po_id, n = Counter(i["po_id"] for i in table("invoices")).most_common(1)[0]
    out = call(p.lookup_invoices, po_id)
    assert n > 1 and out["count"] == n
    assert all(i["po_id"] == po_id for i in out["results"])


@pytest.mark.parametrize("tool", p.LOOKUP_TOOLS, ids=lambda t: t.name)
@pytest.mark.parametrize("value", ["does-not-exist", "", "   "])
def test_missing_or_blank_returns_nothing(tool, value):
    assert call(tool, value) == {"found": False, "count": 0, "results": []}


def test_lookup_does_not_match_partial_text():
    assert not call(p.lookup_item, "Surgical")["found"]
    assert not call(p.lookup_purchase_order, "PO00")["found"]


def test_partial_search_items():
    names = {r["name"] for r in call(p.search_items, "SURG")["results"]}
    assert "Surgical gloves" in names
    assert all("surg" in n.lower() for n in names)


def test_partial_search_is_capped_but_counts_all():
    out = call(p.search_vendors, "surgicals")
    assert out["count"] == len(table("vendors")) > p.MAX_RESULTS
    assert len(out["results"]) == p.MAX_RESULTS


def test_missing_data_file_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(p, "DATA_DIR", tmp_path)
    with pytest.raises(FileNotFoundError):
        call(p.lookup_vendor, "V001")


def test_tools_are_registered_and_read_only():
    for t in p.LOOKUP_TOOLS:
        assert t in TOOLS and t.name not in NEEDS_APPROVAL


def test_tool_runs_through_the_graph():
    from app.graph import build_graph

    class FakeLLM:
        def bind_tools(self, _):
            return self

        def invoke(self, messages):
            if messages[-1].type == "tool":
                return AIMessage(content=messages[-1].content)
            return AIMessage(content="", tool_calls=[{"name": "lookup_vendor", "args": {"id_or_name": "V001"}, "id": "c1"}])

    out = build_graph(FakeLLM()).invoke({"messages": [("user", "vendor V001")]}, {"configurable": {"thread_id": "d6"}})
    assert json.loads(out["messages"][-1].content)["results"][0]["vendor_id"] == "V001"
