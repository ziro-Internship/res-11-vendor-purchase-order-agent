"""Check data/ for integrity. Run: python scripts/validate_data.py"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_data import DATA, gst, gstin_check  # noqa: E402

KEYS = {"vendors": "vendor_id", "items": "item_id", "quotes": "quote_id", "reorders": "reorder_id",
        "purchase_orders": "po_id", "deliveries": "delivery_id", "invoices": "invoice_id"}


def load(name: str) -> list:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def find_exceptions(t: dict) -> set:
    pos = {p["po_id"]: p for p in t["purchase_orders"]}
    found = {(d["po_id"], "short_delivery") for d in t["deliveries"] if d["received_qty"] < pos[d["po_id"]]["qty"]}
    for i in t["invoices"]:
        p = pos[i["po_id"]]
        if i["unit_price_paise"] != p["unit_price_paise"]:
            found.add((i["po_id"], "price_mismatch"))
        if i["qty"] > p["qty"]:
            found.add((i["po_id"], "over_billed"))
    bills = Counter((i["vendor_id"], i["invoice_no"], i["po_id"]) for i in t["invoices"])
    return found | {(po, "duplicate_invoice") for (_, _, po), n in bills.items() if n > 1}


def validate() -> list[str]:
    t = {name: load(name) for name in KEYS}
    errors = []
    ids = {}
    for name, key in KEYS.items():
        ids[key] = {r[key] for r in t[name]}
        if len(ids[key]) != len(t[name]):
            errors.append(f"{name}: duplicate {key}")
    for name, key in KEYS.items():
        for r in t[name]:
            for fk in ("vendor_id", "item_id", "reorder_id", "po_id"):
                if fk != key and fk in r and r[fk] not in ids[fk]:
                    errors.append(f"{name} {r[key]}: unknown {fk}")
    for v in t["vendors"]:
        g = v["gstin"]
        if len(g) != 15 or g[:2] != v["state_code"] or gstin_check(g[:14]) != g[14]:
            errors.append(f"{v['vendor_id']}: bad GSTIN")
    for p in t["purchase_orders"]:
        sub = p["qty"] * p["unit_price_paise"]
        if (p["subtotal_paise"], p["gst_paise"], p["total_paise"]) != (sub, gst(sub, p["gst_rate_pct"]), sub + p["gst_paise"]):
            errors.append(f"{p['po_id']}: wrong totals")
    if find_exceptions(t) != {(e["po_id"], e["type"]) for e in load("expected_exceptions")}:
        errors.append("exceptions found do not match expected_exceptions.json")
    return errors


if __name__ == "__main__":
    problems = validate()
    print("\n".join(problems) or "OK")
    raise SystemExit(bool(problems))
