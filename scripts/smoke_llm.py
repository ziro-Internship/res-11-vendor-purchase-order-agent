"""Check tool selection with a real model. Needs LLM_MODEL and its key in .env.

Run: python scripts/smoke_llm.py   (approves nothing)
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.graph import build_graph  # noqa: E402
from app.service import ask  # noqa: E402

CASES = [
    ("Show vendor V001", "lookup_vendor"),
    ("Which items have 'surg' in the name?", "search_items"),
    ("Make the PO document for PO0001", "generate_po_document"),
    ("Give me the delivery report for PO0001", "delivery_report"),
    ("Send vendor V001 this message: please confirm the delivery date", "send_message"),
    ("Schedule a delivery", None),
]

if __name__ == "__main__":
    load_dotenv()
    if not os.getenv("LLM_MODEL", "").strip():
        raise SystemExit("Set LLM_MODEL first. This script does not run in offline mode.")
    graph, failed = build_graph(), 0
    for n, (text, expected) in enumerate(CASES):
        out = ask(graph, f"smoke-{n}", text)
        passed = out.selected_tool == expected and out.status != "error"
        failed += not passed
        print(f"{'PASS' if passed else 'FAIL'} | {text} | {out.selected_tool} | {out.status}")
    raise SystemExit(bool(failed))
