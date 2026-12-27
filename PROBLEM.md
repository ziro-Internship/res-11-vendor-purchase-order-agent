# Problem & users (Day 2)

## Who uses this agent
A mid-size hospital (assumed 100-300 beds) buying medicines and consumables from a few dozen vendors.

| User | Does | Tech comfort |
|---|---|---|
| Purchase officer (primary) | Collects quotes, raises POs | Excel, WhatsApp |
| Stores keeper | Receives and counts goods | Basic |
| Purchase manager | Approves spend | Approves on phone |
| Accounts executive | Checks and pays bills | Accounting software |

## Their pain today
These are working assumptions, not yet checked with a real hospital.

**Phone ordering**
- Rates are collected by calling vendors one by one, so comparison is slow and often skipped.
- Orders placed verbally leave no record of item, quantity or rate.
- Vendors and staff disagree later on what was ordered.

**Billing**
- Bills are matched to orders and delivery challans by hand.
- Short deliveries and rate differences get paid unnoticed.
- The same bill can be entered and paid twice.

## User stories
1. As a purchase officer, I want approved reorder items compared across approved vendors so that I can pick the cheapest one that delivers in time without phoning each.
2. As a purchase officer, I want a draft PO with rates, GST and totals so that orders are written down and free of arithmetic errors.
3. As a purchase manager, I want to approve or reject each PO before it is sent so that no money is committed without authority.
4. As a stores keeper, I want to record received quantities against a PO so that shortages are flagged the same day.
5. As an accounts executive, I want each bill matched to its PO and delivery so that over-billing, rate changes and duplicates are held before payment.

## What success looks like (targets, to be measured)
- Draft PO from an approved reorder item in under 2 minutes.
- 100% of the seeded billing discrepancies in the test data flagged, with no false flags.
- 0 POs sent without human approval.
