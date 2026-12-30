"""Day 4: synthetic procurement data. Run: python scripts/generate_data.py"""
import argparse
import json
import random
import string
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

DATA = Path(__file__).resolve().parents[1] / "data"
HOME_STATE = "36"  # Telangana
STATES = [("36", "Hyderabad"), ("36", "Warangal"), ("29", "Bengaluru"), ("33", "Chennai"), ("27", "Pune")]
# name, unit, illustrative GST %, illustrative base price in paise
ITEMS = [
    ("Surgical gloves", "pair", 12, 1800), ("3-ply mask", "piece", 5, 200), ("5 ml syringe", "piece", 12, 450),
    ("IV cannula 20G", "piece", 12, 2200), ("IV set", "piece", 12, 1800), ("Normal saline 500 ml", "bottle", 5, 3500),
    ("Paracetamol 500 mg", "strip", 5, 1200), ("Cotton roll 500 g", "roll", 5, 18000),
    ("Gauze swabs", "pack", 5, 9000), ("Hand sanitiser 500 ml", "bottle", 18, 14000),
    ("Catheter 16Fr", "piece", 12, 6500), ("ECG electrodes", "pack", 12, 25000),
]
CHARS = string.digits + string.ascii_uppercase


def gstin_check(first14: str) -> str:
    total = 0
    for i, c in enumerate(first14):
        p = CHARS.index(c) * (1 + i % 2)
        total += p // 36 + p % 36
    return CHARS[(36 - total % 36) % 36]


def gst(subtotal: int, rate: int) -> int:
    return (subtotal * rate + 50) // 100


def build(seed: int = 42) -> tuple[dict, list]:
    rng = random.Random(seed)
    Faker.seed(seed)
    fake = Faker("en_IN")
    t = {k: [] for k in ("vendors", "items", "quotes", "reorders", "purchase_orders", "deliveries", "invoices")}

    for i in range(1, 21):
        state, city = rng.choice(STATES)
        # PAN part starts "ZZZ" so the made-up GSTIN is easy to spot as fake.
        base = f"{state}ZZZC{rng.choice(string.ascii_uppercase)}{rng.randrange(10000):04d}{rng.choice(string.ascii_uppercase)}1Z"
        t["vendors"].append({"vendor_id": f"V{i:03d}", "name": f"{fake.last_name()} Surgicals (synthetic)", "city": city,
                             "state_code": state, "gstin": base + gstin_check(base), "email": f"v{i:03d}@example.com",
                             "approved": i % 7 != 0})
    for i, (name, unit, rate, _) in enumerate(ITEMS, 1):
        t["items"].append({"item_id": f"I{i:03d}", "name": name, "unit": unit, "gst_rate_pct": rate})
    for item, (*_, price) in zip(t["items"], ITEMS, strict=True):
        for v in rng.sample(t["vendors"], 6):
            t["quotes"].append({"quote_id": f"Q{len(t['quotes']) + 1:04d}", "vendor_id": v["vendor_id"], "item_id": item["item_id"],
                                "unit_price_paise": price * rng.randrange(85, 121) // 100, "lead_days": rng.randint(1, 10),
                                "available_qty": rng.randrange(500, 5001, 100), "valid_until": "2027-03-31"})

    approved = {v["vendor_id"]: v for v in t["vendors"] if v["approved"]}
    for i in range(1, 101):
        item = rng.choice(t["items"])
        day = date(2026, 9, 1) + timedelta(days=rng.randrange(90))
        r = {"reorder_id": f"R{i:04d}", "item_id": item["item_id"], "qty": rng.randrange(100, 501, 50),
             "need_by": (day + timedelta(days=14)).isoformat(), "approved_on": day.isoformat(), "status": "open"}
        t["reorders"].append(r)
        if i > 80:  # left open for the agent to work on
            continue
        options = [q for q in t["quotes"] if q["item_id"] == item["item_id"] and q["vendor_id"] in approved
                   and q["available_qty"] >= r["qty"]]
        if not options:
            continue
        q = min(options, key=lambda q: (q["unit_price_paise"], q["lead_days"], q["vendor_id"]))
        r["status"] = "ordered"
        sub = r["qty"] * q["unit_price_paise"]
        tax = gst(sub, item["gst_rate_pct"])
        t["purchase_orders"].append({
            "po_id": f"PO{len(t['purchase_orders']) + 1:04d}", "reorder_id": r["reorder_id"], "vendor_id": q["vendor_id"],
            "item_id": item["item_id"], "qty": r["qty"], "unit_price_paise": q["unit_price_paise"],
            "gst_rate_pct": item["gst_rate_pct"], "subtotal_paise": sub, "gst_paise": tax, "total_paise": sub + tax,
            "tax_type": "CGST+SGST" if approved[q["vendor_id"]]["state_code"] == HOME_STATE else "IGST",
            "po_date": (day + timedelta(days=1)).isoformat()})

    expected = []
    for n, po in enumerate(t["purchase_orders"], 1):
        kind = {0: "short_delivery", 3: "price_mismatch", 6: "over_billed", 9: "duplicate_invoice"}.get(n % 12)
        received = po["qty"] - 10 if kind == "short_delivery" else po["qty"]
        billed = po["qty"] + 10 if kind == "over_billed" else po["qty"]
        price = po["unit_price_paise"] + 50 if kind == "price_mismatch" else po["unit_price_paise"]
        day = date.fromisoformat(po["po_date"]) + timedelta(days=rng.randint(2, 10))
        t["deliveries"].append({"delivery_id": f"D{n:04d}", "po_id": po["po_id"], "received_qty": received,
                                "received_on": day.isoformat()})
        tax = gst(billed * price, po["gst_rate_pct"])
        for _ in range(2 if kind == "duplicate_invoice" else 1):
            t["invoices"].append({"invoice_id": f"INV{len(t['invoices']) + 1:04d}", "po_id": po["po_id"],
                                  "vendor_id": po["vendor_id"], "invoice_no": f"B/26-27/{n:04d}", "qty": billed,
                                  "unit_price_paise": price, "gst_paise": tax, "total_paise": billed * price + tax,
                                  "invoice_date": day.isoformat()})
        if kind:
            expected.append({"po_id": po["po_id"], "type": kind})
    return t, expected


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    tables, expected = build(ap.parse_args().seed)
    for name, rows in {**tables, "expected_exceptions": expected}.items():
        (DATA / f"{name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, len(rows))
