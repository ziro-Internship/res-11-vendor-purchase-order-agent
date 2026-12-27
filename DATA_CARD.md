# Data card (Day 4)

- **What:** synthetic hospital procurement data for one Hyderabad buyer.
- **How made:** `python scripts/generate_data.py` (Faker `en_IN` + Python random, seed 42). No LLM was used, so there are no prompts.
- **Check:** `python scripts/validate_data.py` (unique ids, references, GSTIN format and checksum, PO totals, seeded exceptions).
- **Real data?** No. GSTINs are made up (PAN part starts `ZZZ`), emails use example.com.

## Row counts
| File | Rows |
|---|---|
| vendors | 20 |
| items | 12 |
| quotes | 72 |
| reorders | 100 |
| purchase_orders | 80 |
| deliveries | 80 |
| invoices | 86 |
| expected_exceptions | 26 |

`expected_exceptions` is the answer key for bill matching, not an agent input.

## Known gaps
- GST rates and prices are illustrative, not checked against current rate schedules.
- One item per PO; no partial or split deliveries, returns or credit notes.
- No batch numbers, expiry dates or item specifications.
- Invoice GST arithmetic is not independently validated.
- `sample.json` is left over from the template and is still used by the example tools.
