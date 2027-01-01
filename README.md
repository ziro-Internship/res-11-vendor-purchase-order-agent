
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

## Docker deployment

**Needs:** Docker Engine with Compose 2.24 or newer, and internet access to build.

### Set up and start
```bash
cp .env.example .env            # optional: without it the agent runs in offline mode
docker compose up -d --build
docker compose ps               # STATUS shows "healthy" after about 30 seconds
curl http://127.0.0.1:8000/health
```
Open http://127.0.0.1:8000 for the web chat.

For a real model set all three in `.env`, then rebuild:
```
LLM_MODEL=google_genai:gemini-2.5-flash
LLM_PACKAGE=langchain-google-genai
GOOGLE_API_KEY=your-key
```
If `LLM_MODEL` is set without the matching `LLM_PACKAGE`, the container restarts in a loop.

### Endpoints
| Method and path | Purpose |
|---|---|
| `GET /` | Web chat |
| `GET /health` | Health check |
| `POST /chat` | `{"thread_id": "...", "message": "..."}` |
| `POST /approve` | `{"thread_id": "...", "approve": true, "action_id": "..."}` |
| `GET /docs` | API documentation |

### Logs, check, stop
```bash
docker compose logs -f agent
docker compose exec agent python scripts/check_tracing.py   # if Langfuse keys are set
docker compose down             # keeps the data
docker compose down -v          # also DELETES chat memory and mock records
```

### Demo server
1. Install Docker on the server and clone this repository.
2. Create `.env` on the server itself (`chmod 600 .env`). Never commit or copy it into the image.
3. Run `docker compose up -d --build` and check `docker compose ps`.
4. From your own computer open a tunnel, then browse to http://127.0.0.1:8000:
   ```bash
   ssh -L 8000:127.0.0.1:8000 user@your-server
   ```
To give others a URL, put a reverse proxy with HTTPS **and a password** in front. Do not set `BIND_ADDRESS=0.0.0.0` on a public server without that: anyone who can reach the app can approve actions.

### Limitations
- No login or HTTPS built in. Payments and messages are mocks.
- Run one container only; approval locks are per process.
- A Langfuse server on the host is not reachable as `localhost` from inside the container.
- Data lives in the `agent-data` volume. Back it up if it matters.

## Verifying the deployment

### Windows Docker Desktop
Start Docker Desktop (Linux containers), then in PowerShell from the repository folder:
```powershell
python scripts/verify_deployment.py
python scripts/verify_deployment.py --proxy
```
Only Python's standard library is needed. Ports 18000, 18080 and 18443 must be free.

### Official base image
```powershell
docker pull python:3.12-slim
docker compose build --pull --no-cache
```
The `docker` GitHub workflow also runs both checks on the official image for every push.

### Real LLM (billable)
Set `LLM_MODEL` and the matching key in `.env`, and install the provider package.
```powershell
python -m pip install -r requirements.txt langchain-google-genai
$env:RUN_INTEGRATION="1"; python -m pytest tests/integration -v -rs; Remove-Item Env:RUN_INTEGRATION
```
On Linux or macOS: `RUN_INTEGRATION=1 python -m pytest tests/integration -v -rs`.

### Real LLM and Langfuse from inside the container
Set `LLM_MODEL`, `LLM_PACKAGE`, the model key and the three `LANGFUSE_*` values in `.env`.
```bash
docker compose up -d --build
docker compose exec agent python scripts/verify_live.py
```
It passes only if a real model chose the tool **and** Langfuse returns that request's trace with the turn, agent node, model call and tool call.

## Public demo on a Linux VM
You need a VM, a domain name whose DNS A record points to it, and ports 80 and 443 open. Keep port 8000 closed.
```bash
# Install Docker Engine and the Compose plugin: https://docs.docker.com/engine/install/
git clone https://github.com/ziro-Internship/res-11-vendor-purchase-order-agent.git
cd res-11-vendor-purchase-order-agent
cp .env.example .env && cp proxy.env.example proxy.env
chmod 600 .env proxy.env
docker run --rm -it caddy:2 caddy hash-password    # paste the result into proxy.env, in single quotes
nano .env proxy.env
docker compose --env-file .env --env-file proxy.env -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```
Check from another computer:
```bash
curl -i https://YOUR_DOMAIN/health            # 401 without the password
curl -u demo https://YOUR_DOMAIN/health       # 200 after entering it
curl -m 5 http://YOUR_DOMAIN:8000/health      # must fail
```
Use the same `--env-file` and `-f` options for `ps`, `logs` and `down`. Everyone with the password shares one level of access and can approve actions.

### Troubleshooting
| Symptom | Fix |
|---|---|
| `Cannot connect to the Docker daemon` | Start Docker Desktop, or `sudo systemctl start docker` |
| `port is already allocated` | Stop whatever uses the port, or set `APP_PORT` |
| Container keeps restarting | `docker compose logs agent`; usually `LLM_MODEL` set without `LLM_PACKAGE` |
| `.env` changes ignored | `docker compose up -d --force-recreate` (add `--build` if `LLM_PACKAGE` changed) |
| Password always refused | `BASIC_AUTH_HASH` must be in single quotes |
| No certificate | Check DNS and ports 80/443, then `logs caddy` |
| `Langfuse: FAIL` | `docker compose exec agent python scripts/check_tracing.py` |
