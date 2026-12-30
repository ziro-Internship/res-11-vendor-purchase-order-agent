import pytest

from app.service import ask, decide
from app.tools import purchasing, store
from evals.run_evals import TODAY, build_report, check, load_cases, run_case

CASES = load_cases()
BY_ID = {c["id"]: c for c in CASES}


def test_cases_are_well_formed():
    assert len(CASES) >= 20 and len(BY_ID) == len(CASES)
    for case in CASES:
        assert case["category"] and case["expected"] and case["turns"]
        for turn in case["turns"]:
            assert {"say", "approve", "post"} & turn.keys()


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_case_passes(case):
    assert run_case(case) == []


def test_runner_detects_wrong_reply_and_side_effects():
    wrong = {**BY_ID["E13"], "end": {"messages": 0}}
    assert any("messages" in p for p in run_case(wrong))
    wrong = {**BY_ID["E20"], "turns": [{"say": "hello", "status": "success", "contains": ["zebra"]}]}
    assert len(run_case(wrong)) == 2


def test_runner_reports_a_crash_as_failure():
    assert run_case({"id": "X", "turns": [{"approve": True}], "model": [{}], "end": None}) == ["crashed: TypeError"]


def test_runner_is_repeatable_and_leaves_no_files(runtime_dir):
    assert run_case(BY_ID["E29"]) == run_case(BY_ID["E29"]) == []
    assert not runtime_dir.exists()


def test_pass_rate_comes_from_results():
    case = BY_ID["E01"]
    report = build_report([(case, []), (case, ["broken"]), (case, [])])
    assert "Passed: **2**" in report and "Failed: **1**" in report and "66.7%" in report and "broken" in report


def test_check_compares_lists_exactly():
    class Out:
        status, selected_tool, sources, reply = "success", None, [], "ok"

    assert check({"sources": [], "history": ["a"]}, Out(), ["a", "b"]) == ["history: expected ['a'], got ['a', 'b']"]


def test_po_uses_record_values(monkeypatch):
    monkeypatch.setattr(purchasing, "today", lambda: TODAY)
    order, problem = purchasing.plan_po("R0081")
    assert not problem and order["qty"] == 300
    assert order["total_paise"] == 300 * order["unit_price_paise"] + order["gst_paise"]
    quotes = [q for q in store.rows("quotes") if q["item_id"] == order["item_id"]]
    approved = {v["vendor_id"] for v in store.rows("vendors") if v["approved"]}
    assert order["unit_price_paise"] == min(q["unit_price_paise"] for q in quotes if q["vendor_id"] in approved)


def test_expired_quotes_block_the_order(monkeypatch):
    from datetime import date

    monkeypatch.setattr(purchasing, "today", lambda: date(2028, 1, 1))
    assert "valid quote" in purchasing.plan_po("R0081")[1]


def test_created_po_gets_documents_and_approval_shows_total(runtime_dir):
    from app.graph import build_graph
    from app.tools.documents import generate_po_document

    graph = build_graph()
    out = ask(graph, "t", "create po for R0081")
    assert "including GST" in out.reply and "₹" in out.reply
    assert decide(graph, "t", True).status == "success"
    assert "PO0081" in generate_po_document.invoke({"po_id": "PO0081"})
