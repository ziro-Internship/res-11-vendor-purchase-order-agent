# Agent design (Day 5)

Status: design only. The code still has the template tools; the tools below are planned.

## Principle
The LLM reads requests and explains results. Vendor choice, money maths and bill matching are plain Python, so they are repeatable and testable.

## Graph
```mermaid
flowchart TD
    S([START]) --> A[agent]
    A -->|no tool call| E([END])
    A -->|read or draft tool| T[tools]
    A -->|risky tool| H{approval: human}
    H -->|approve| T
    H -->|reject| X[record rejection] --> A
    T --> A
```

## State
| Key | Holds |
|---|---|
| messages | chat history |
| pending_action | risky tool call awaiting a person |
| approved | one-time permission for that call, then reset |

POs, bills and the audit trail live in the data store, not in graph state.

## Tools
| Tool | Does | Approval |
|---|---|---|
| list_open_reorders() | approved reorders without a PO | no |
| compare_quotes(reorder_id) | ranked eligible quotes | no |
| draft_po(reorder_id, quote_id) | totals and GST, saved as draft | no |
| issue_po(po_id) | marks issued and sends to vendor | **yes** |
| record_delivery(po_id, qty) | saves received quantity | **yes** |
| match_invoice(invoice_id) | PO / delivery / bill match | no |
| resolve_exception(invoice_id, decision) | releases or rejects a held bill | **yes** |

## Vendor selection rule
Eligible: approved vendor, valid quote, enough quantity, today + lead_days ≤ need_by.
Rank: lowest unit price, then shortest lead time, then vendor_id. If none is eligible, escalate to the purchase officer.

## Human approval points
1. Issuing a PO: commits money.
2. Recording a delivery: changes what will be paid.
3. Resolving a billing exception: releases or blocks payment.

One approval covers one tool call. Several risky calls in one turn are approved one at a time.

## The agent must never
- Invent prices, vendors or quantities.
- Order from an unapproved vendor or without an approved reorder.
- Issue a PO or release a bill without approval.

## Gaps in the current template code (to fix in Days 9-11)
- Reject clears `pending_action` but leaves the tool call unanswered, which real LLM APIs refuse.
- One approval lets every tool call in that turn run.
- `/approve` does not check that something is pending, and has no authentication.
- Memory is in-process, so it is lost on restart.

## Implemented purchase order step (Day 14)
`create_purchase_order(reorder_id)` replaces the planned `draft_po` and `issue_po` pair. It uses the vendor selection rule above with one change: an overdue need-by date does not block the order, it is shown as a warning to the approver. Orders are saved locally and not sent.
