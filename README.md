
# 🏥 AI-Powered Vendor Purchase Order Agent

### RES-11 | Ziro Internship Project

An intelligent hospital procurement automation system designed to streamline vendor management, purchase order generation, price comparison, and delivery-to-invoice reconciliation using AI agents.

---

## 📌 Project Overview

The **AI-Powered Vendor Purchase Order Agent** is an intelligent automation solution designed to optimize the hospital procurement process.

Hospitals regularly procure medical equipment, medicines, consumables, and other essential supplies from multiple vendors. Managing these purchases manually can lead to delays, pricing inefficiencies, errors in purchase orders, and discrepancies between delivered goods and vendor invoices.

This project aims to develop an AI-powered agent that automates key procurement operations by processing approved reorder lists, comparing vendor prices, generating purchase orders, and matching delivery records with vendor bills.

The system will improve procurement efficiency, reduce manual workload, and support accurate and transparent purchasing decisions.

## 🎯 Objectives

- Automate procurement workflows using AI agents.
- Process approved hospital reorder lists.
- Compare prices across multiple vendors.
- Identify suitable vendors based on price and availability.
- Generate structured purchase orders.
- Track purchase order status and delivery information.
- Match delivered goods against purchase orders.
- Reconcile vendor bills with delivery records.
- Detect discrepancies and flag exceptions for human review.
- Improve procurement accuracy, efficiency, and transparency.

## ⚙️ Core Features

### 1. Approved Reorder List Processing
- Accept approved reorder lists from hospital inventory systems.
- Extract item names, quantities, specifications, and required delivery dates.
- Validate procurement requirements before processing.

### 2. Vendor Price Comparison
- Retrieve vendor quotations and pricing information.
- Compare prices across multiple approved vendors.
- Consider product specifications, availability, and delivery timelines.
- Recommend the most suitable vendor based on defined procurement criteria.

### 3. Purchase Order Generation
- Generate structured purchase orders.
- Include vendor details, item descriptions, quantities, unit prices, and total costs.
- Maintain purchase order records.
- Require appropriate authorization before issuing purchase orders.

### 4. Delivery-to-Bill Matching
- Compare received goods against the corresponding purchase order.
- Match vendor bills with purchase order and delivery records.
- Identify quantity mismatches, price discrepancies, missing items, and duplicate invoices.
- Flag exceptions for manual review.

### 5. AI Agent Workflow Automation
- Automate repetitive procurement tasks.
- Coordinate different stages of the procurement workflow.
- Maintain execution status and traceability.
- Escalate uncertain or exceptional cases to authorized personnel.

## 🔄 Proposed Workflow

```mermaid
flowchart TD
    A[Approved Reorder List] --> B[Requirement Processing]
    B --> C[Retrieve Approved Vendors]
    C --> D[Compare Vendor Prices]
    D --> E[Recommend Suitable Vendor]
    E --> F[Human Approval]
    F --> G[Generate Purchase Order]
    G --> H[Vendor Fulfillment]
    H --> I[Goods Delivery]
    I --> J[Delivery Verification]
    J --> K[Vendor Bill Matching]
    K --> L{Discrepancy Found?}
    L -->|No| M[Reconciliation Complete]
    L -->|Yes| N[Flag Exception]
    N --> O[Human Review and Resolution]
```

## 🏗️ Proposed Architecture

The system will follow a modular AI-agent architecture.

| Component | Responsibility |
|---|---|
| Reorder Processing Agent | Processes approved reorder requirements |
| Vendor Comparison Agent | Compares prices, availability, and delivery terms |
| Purchase Order Agent | Creates structured purchase orders |
| Delivery Verification Agent | Validates delivered goods |
| Invoice Matching Agent | Matches vendor bills with PO and delivery records |
| Workflow Orchestrator | Coordinates agent execution |
| Database Layer | Stores vendors, reorder lists, POs, deliveries, and bills |
| Human Approval Layer | Handles authorization and exceptions |

## 🛠️ Technology Stack

The final technology stack will be selected during development.

| Layer | Proposed Technologies |
|---|---|
| Programming Language | Python |
| AI Agent Framework | LangGraph / LangChain |
| Large Language Model | Gemini / OpenAI |
| Backend API | FastAPI |
| Database | PostgreSQL |
| Data Processing | Pandas |
| Document Processing | PDF / Excel parsing libraries |
| Frontend | Streamlit or React |
| Version Control | Git & GitHub |

## 📂 Proposed Project Structure

```text
res-11-vendor-purchase-order-agent/
│
├── app/
│   ├── agents/
│   │   ├── reorder_agent.py
│   │   ├── vendor_comparison_agent.py
│   │   ├── purchase_order_agent.py
│   │   ├── delivery_verification_agent.py
│   │   └── invoice_matching_agent.py
│   │
│   ├── workflows/
│   │   └── procurement_workflow.py
│   │
│   ├── services/
│   │   ├── vendor_service.py
│   │   ├── purchase_order_service.py
│   │   └── invoice_service.py
│   │
│   ├── database/
│   │   └── models.py
│   │
│   └── api/
│       └── routes.py
│
├── data/
│   ├── reorder_lists/
│   ├── vendor_quotations/
│   ├── delivery_records/
│   └── invoices/
│
├── tests/
│
├── .env.example
├── .gitignore
├── requirements.txt
├── main.py
└── README.md
```

*Note: This is a proposed structure and may change during implementation.*

## 🔐 Security and Reliability

- Vendor selection restricted to approved vendors.
- Human authorization before purchase order issuance.
- Validation of quantities, prices, and product specifications.
- Secure handling of financial and procurement information.
- Audit logging for procurement activities.
- Exception handling for mismatches and invalid data.
- Protection of API keys and database credentials using environment variables.

## 🚀 Development Roadmap

| Phase | Tasks | Status |
|---|---|---|
| Phase 1 | Project setup and requirement analysis | Planned |
| Phase 2 | Database design and vendor data preparation | Planned |
| Phase 3 | Approved reorder list processing | Planned |
| Phase 4 | Vendor price comparison | Planned |
| Phase 5 | Purchase order generation | Planned |
| Phase 6 | Delivery-to-bill matching | Planned |
| Phase 7 | AI workflow orchestration | Planned |
| Phase 8 | API and interface development | Planned |
| Phase 9 | Testing and validation | Planned |
| Phase 10 | Documentation and deployment | Planned |

## 📈 Expected Outcomes

- Reduced manual procurement workload.
- Faster purchase order processing.
- Improved vendor price transparency.
- More accurate purchase order generation.
- Better delivery and invoice reconciliation.
- Early detection of procurement discrepancies.
- Improved operational efficiency in hospital supply management.

## 🧪 Testing Strategy

The system will be validated using scenarios such as:

- Processing valid approved reorder lists.
- Comparing quotations from multiple vendors.
- Generating purchase orders with correct quantities and prices.
- Matching complete deliveries with purchase orders.
- Detecting partial deliveries and incorrect quantities.
- Identifying invoice price mismatches.
- Detecting duplicate bills.
- Verifying human approval requirements.

## 📌 Project Status

🚧 **Planning and development preparation stage.**

The project will be developed incrementally, with each procurement workflow implemented, tested, and validated before integration into the complete AI agent system.

## 👨‍💻 Repository

[RES-11 Vendor Purchase Order Agent](https://github.com/ziro-Internship/res-11-vendor-purchase-order-agent)

---

*Developed as part of the Ziro Internship — RES-11 Vendor Purchase Order Agent.*

## Tracing (optional)
Install dependencies into the same Python that runs the tests, then run them through it:
```bash
python -m pip install -r requirements.txt
python -m pytest
```
The tracing tests need `langfuse` and `opentelemetry-sdk`. To send traces, set the three `LANGFUSE_*` values from `.env.example`.
