# Data schema (Day 3)

All data is synthetic. Money is integer **paise** (₹1 = 100) to avoid rounding errors. Dates are ISO 8601. One JSON file per table in `data/`.

## Tables
| Table | Fields (first is the primary key) |
|---|---|
| vendors | vendor_id, name, city, state_code, gstin, email, approved (bool) |
| items | item_id, name, unit, gst_rate_pct |
| quotes | quote_id, vendor_id, item_id, unit_price_paise, lead_days, available_qty, valid_until |
| reorders | reorder_id, item_id, qty, need_by, approved_on, status (`ordered`/`open`) |
| purchase_orders | po_id, reorder_id, vendor_id, item_id, qty, unit_price_paise, gst_rate_pct, subtotal_paise, gst_paise, total_paise, tax_type, po_date |
| deliveries | delivery_id, po_id, received_qty, received_on |
| invoices | invoice_id, po_id, vendor_id, invoice_no, qty, unit_price_paise, gst_paise, total_paise, invoice_date |

A PO covers one item, which keeps matching simple for this version.

## Sample rows
First row of each table, from `data/`.
```json
{"vendor_id": "V001", "name": "Choudhury Surgicals (synthetic)", "city": "Hyderabad", "state_code": "36", "gstin": "36ZZZCA4506H1Z9", "email": "v001@example.com", "approved": true}
{"item_id": "I001", "name": "Surgical gloves", "unit": "pair", "gst_rate_pct": 12}
{"quote_id": "Q0001", "vendor_id": "V009", "item_id": "I001", "unit_price_paise": 1962, "lead_days": 5, "available_qty": 4500, "valid_until": "2027-03-31"}
{"reorder_id": "R0001", "item_id": "I011", "qty": 300, "need_by": "2026-11-08", "approved_on": "2026-10-25", "status": "ordered"}
{"po_id": "PO0001", "reorder_id": "R0001", "vendor_id": "V010", "item_id": "I011", "qty": 300, "unit_price_paise": 5915, "gst_rate_pct": 12, "subtotal_paise": 1774500, "gst_paise": 212940, "total_paise": 1987440, "tax_type": "CGST+SGST", "po_date": "2026-10-26"}
{"delivery_id": "D0001", "po_id": "PO0001", "received_qty": 300, "received_on": "2026-10-30"}
{"invoice_id": "INV0001", "po_id": "PO0001", "vendor_id": "V010", "invoice_no": "B/26-27/0001", "qty": 300, "unit_price_paise": 5915, "gst_paise": 212940, "total_paise": 1987440, "invoice_date": "2026-10-30"}
```

## How tables connect
- quotes → vendors, items
- reorders → items
- purchase_orders → reorders, vendors, items
- deliveries → purchase_orders
- invoices → purchase_orders, vendors
