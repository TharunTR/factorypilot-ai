# FactoryPilot AI

**Connected Manufacturing Intelligence Platform** for Indian manufacturing SMEs — powered by **Sarvam AI**.

> **Core Chain:** `Machine problem → maintenance workflow → spare-part availability → procurement impact → production delay → financial impact → management action`  
> Plus customer demand and quality feedback connected directly back to production and maintenance decisions.

---

## Platform Architecture

```mermaid
flowchart TB
    subgraph Pillars["Four Connected Manufacturing Pillars"]
        M["Maintenance<br/>Breakdowns, work orders,<br/>technicians, downtime"]
        I["Inventory<br/>Spare parts, stock cover,<br/>procurement, shortages"]
        C["Cost Intelligence<br/>Inflation, supplier costs,<br/>margin & downtime impact"]
        K["Market Intelligence<br/>Demand, customer feedback,<br/>quality & trend signals"]
    end

    subgraph Core["Shared Intelligence & Decision Layer"]
        AI["Sarvam AI (7 verified products)"]
        DATA["Verified Factory Data & Audit Trail"]
        RULES["Deterministic Business Rules & State Machine"]
    end

    subgraph CC["Management Command Center"]
        OUT["Production Impact • Financial Impact • Risks • Recommended Actions"]
    end

    M --> Core
    I --> Core
    C --> Core
    K --> Core
    Core --> CC
```

### The 4 Pillars
1. **Maintenance** — Trilingual QR machine stickers (`/?machine=CNC-04`), voice/text breakdown intake, clarification gate, duplicate dispatch warnings, RBAC approval workflow, technician execution, immutable raw transcript & audit trail, CSV export.
2. **Inventory** — Spare parts & raw material register, deterministic `days_of_cover` / shortage / excess stock engine, recommended PO quantities, spare-part deduction on work-order closure (`parts_used`), and live cross-linking to production jobs.
3. **Cost Intelligence** — Inflation & Margin Shield (baseline vs. current cost, weighted inflation %, monthly ₹ impact, target-margin pass-through price suggestion), supplier cost-hike alerts on short SKUs, owner-configured hourly downtime INR rates, and exact-hash AI response caching.
4. **Market Intelligence** — Multilingual customer review & feedback intake (English, Hindi, Kannada, Hinglish) classified via `sarvam-prism` (`sentiment`, `topic`, `action_signal`) and linked back to impacted production batches.

### Management Command Center (`GET /api/v1/command-center`)
Consolidates every open breakdown into a single verified causal chain:
- Spare-part availability and PO cost
- Supplier inflation alerts
- At-risk production orders (machine down or required SKU short)
- Negative customer quality/delivery signals on affected products
- Measured downtime + known ₹ exposure
- Prioritized, human-approved recommended actions
- **6:00 PM Spoken Owner Briefing** (`sarvam-105b-conversations` + `bulbul:v4-flash`)

---

## Sarvam AI Integration (7 Verified Products)

| Product | Model ID | Role in FactoryPilot AI | Verification Status |
| :--- | :--- | :--- | :--- |
| **Saaras** | `saaras:v4` | Multilingual voice reporting with machine `keyterms` (JSON array string) | Live verified (`916ms`) |
| **Sarvam 105B** | `sarvam-105b` / `sarvam-105b-conversations` | Structured extraction, clarification detection, executive insights & 6 PM briefings | Live verified (`412ms–1419ms`, `0` reasoning tokens on `-conversations`) |
| **Bulbul** | `bulbul:v4-flash` | Spoken operator confirmations & management handover briefings (with text fallback) | Live verified (`985ms–1193ms`) |
| **EmbeddingGemma 2** | `embeddinggemma-2` | Semantic retrieval across past breakdowns & digitized manuals (`768-dim`, keyword fallback) | Live verified (`626ms–687ms`) |
| **Sarvam Vision** | `sarvam-vision-v1` | Async Document AI for CNC manuals, schedules, checklists & spare parts (`/doc-ai/v1/job/*`) | Mock-tested *(live PDF upload ready)* |
| **Mayura** | `mayura:v1` | Operational translation across 11 Indian languages + English (`modern-colloquial` / `code-mixed`) | Live verified (`920ms–1558ms`) |
| **Sarvam Prism** | `sarvam-prism` | Calibrated triage, routing & customer sentiment classification (`0` output tokens; **never** safety decisions) | Live verified (`166ms–563ms`) |

> **Safety Boundary:** AI proposes, retrieves, translates, and summarizes only. FactoryPilot AI **never** controls machinery, **never** declares equipment safe via AI, **never** computes financial math in an LLM, and **always** requires human confirmation and approval.

---

## Implementation Sequence Status

| Phase | Work | Status |
| :---: | :--- | :--- |
| 1 | Shared data model & relationships (in-memory, swap-ready for SQL) | Completed |
| 2 | Connect maintenance with spare-parts inventory (`required_part_skus`, `parts_used` deduction) | Completed |
| 3 | Connect inventory, suppliers & procurement inflation alerts | Completed |
| 4 | Deterministic downtime & operational financial impact (`operations_math.py`) | Completed |
| 5 | Integrate production orders & multilingual customer feedback | Completed |
| 6 | Consolidated Management Command Center (`/api/v1/command-center`) | Completed |
| 7 | Integrate & live-evaluate 7 Sarvam AI products | Completed *(Vision live PDF pending)* |
| 8 | End-to-end testing & pilot validation | Automated tests passing; real workshop pilot next |

### Post-Expansion Focus (Feature Freeze)
After connecting the full chain, **no further feature expansion**. Engineering concentrates strictly on:
1. Data accuracy and consistency
2. Security and access control
3. Reliability and error handling
4. Real factory pilot
5. Measured ROI (zero fabricated claims)
6. Deployment and commercial readiness (PostgreSQL + hosting)

---

## Repository Structure

```text
factorypilot-ai/
├── backend/app/
│   ├── api/                 # auth, machines, work_orders, analytics, command_center, intelligence, operations_intel, ai
│   ├── core/                # config, logging, security (scrypt + HMAC JWT)
│   ├── integrations/sarvam/ # client, errors, stt, llm, tts, vision, embeddings, translate, prism
│   ├── repositories/        # in-memory store (swap-ready for PostgreSQL)
│   ├── schemas/             # strict Pydantic v2 models
│   ├── services/            # command_center, cost_saver, operations_math
│   ├── workflows/           # backend-enforced work-order state machine
│   └── tests/               # Pytest unit & integration tests
├── frontend/src/
│   ├── app/                 # App shell, Role Entry, EN/HI/KN switcher, QR deep-link
│   ├── components/          # VoiceRecorder, SmartAssistStrip, ShiftBriefingCard, MachineQRModal
│   └── features/            # operator, supervisor, technician, admin (CommandCenter, ExecutiveSuite), intelligence
├── docs/                    # PRD, architecture, Sarvam spec, testing, security, hackathon checklists
├── scripts/                 # test_sarvam_api.py, test_live_workflow.py
└── docker-compose.yml
```

---

## Quick Start

### 1. Environment Setup
```bash
cp .env.example .env
# Set SARVAM_API_KEY locally inside .env (NEVER commit .env)
```

### 2. Backend (FastAPI)
```bash
cd backend
uv venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/uvicorn.exe app.main:app --reload --port 8000
```

### 3. Frontend (React + TypeScript + Vite + Tailwind)
```bash
cd frontend
npm install
npm run dev -- --port 5173
```

Open `http://127.0.0.1:5173/` (or `http://127.0.0.1:5173/?machine=CNC-04` for QR scan mode).  
API Swagger docs: `http://127.0.0.1:8000/docs`.

### 4. Run Tests & Checks
```bash
cd backend && .venv/Scripts/ruff.exe check app ../scripts && .venv/Scripts/pytest.exe
cd frontend && npm run typecheck && npm run build
```

### 5. Docker Compose
```bash
docker compose up --build
```

---

## Key Documentation
- [Product Requirements](docs/product/PRODUCT_REQUIREMENTS.md)
- [Sarvam Integration Spec](docs/integrations/SARVAM_INTEGRATION_SPEC.md)
- [System Architecture](docs/architecture/ARCHITECTURE.md)
- [Testing Log](docs/testing/TESTING.md)
- [Development Status](docs/DEVELOPMENT_STATUS.md)
- [Security Baseline](docs/security/SECURITY.md)
- [Deployment Guide](docs/deployment/DEPLOYMENT.md)
- [Hackathon Rules](docs/hackathon/SARVAM_HACKATHON_RULES.md)
