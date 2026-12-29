# FactoryPilot AI

**Connected Manufacturing Intelligence Platform** for Indian manufacturing SMEs — powered by **Sarvam AI**.

**Live Demo (Vercel Services — Vite + FastAPI, `Sarvam Live`):** https://factorypilot-ai-nu.vercel.app  
*(Verified live on `2026-12-29`: `GET /ready` → `"sarvam_configured": true`, live smoke test `sarvam-105b` `953.1ms`, `bulbul:v4-flash` `2132.78ms`, `0` console/HTTP errors. Also runnable locally or via Docker Compose. Note: current cloud demo uses `STORAGE_MODE=in_memory`.)*

> **Core Chain:** `Machine problem → maintenance workflow → spare-part availability → procurement impact → production delay → financial impact → management action`  
> Plus customer demand and quality feedback connected directly back to production and maintenance decisions.

---

## Accurate Use Case

Indian manufacturing SMEs (CNC machining centers, fabrication units, auto-component suppliers) often manage breakdowns, spare parts, supplier price hikes, and customer quality complaints across disconnected WhatsApp chats, phone calls, Excel sheets, and paper registers.

**What FactoryPilot AI actually does today (verified in code):**
1. Operator scans a laminated trilingual **QR sticker** (`/?machine=CNC-04`) and speaks in **English, Hindi, Kannada, or code-mixed speech** (or types manually if AI is unavailable).
2. **Saaras v4** transcribes using machine `keyterms`; **Sarvam 105B** extracts structured fields and halts incomplete reports at `NEEDS_CLARIFICATION`; **Sarvam Prism** tags incident category and review queue (`0` output tokens).
3. Original operator reports and raw transcripts stay **locked immutably**, separate from corrections and AI proposals.
4. Supervisors approve, assign, and verify with inline **`SmartAssistStrip`** (Prism triage, `Mayura v1` translation, and `EmbeddingGemma 2` similar past repairs + digitized `Sarvam Vision` manuals).
5. Technicians record `parts_used` → spare-part stock auto-deducts and updates shortage alerts; affected production jobs flip to **`AT_RISK`**.
6. **Cost Intelligence** tracks supplier inflation & target-margin pass-through prices; **Market Intelligence** scores multilingual reviews via `sarvam-prism` and links negative quality signals back to production batches.
7. **Management Command Center** links every step into one verified causal chain with prioritized actions, **6:00 PM spoken briefings** (`sarvam-105b-conversations` + `bulbul:v4-flash`), and formula-safe **CSV audit export**.

---

## Why This Is Different

| Dimension | WhatsApp + Paper / Excel | Typical Global CMMS | **FactoryPilot AI** |
| :--- | :--- | :--- | :--- |
| **Shop-floor input** | Lost voice notes | English typed forms | **Trilingual QR → voice in EN/HI/KN/code-mixed** |
| **Duplicate / incomplete intake** | No check | Manual triage | **Clarification gate + `idempotency_key` + open-order warning** |
| **Scope** | Chat only | Tickets only | **Maintenance + Inventory + Cost + Market linked in one chain** |
| **AI UX** | None | Separate chatbot tab | **Embedded inline inside every ticket (`SmartAssistStrip`)** |
| **Pricing architecture** | Free (hidden losses) | USD per operator | **Built for flat per-plant Indian SME deployment** |

---

## How It Saves Money *(Real Mechanisms Built — Zero Fabricated ROI %)*

- **Stops duplicate dispatch & retries:** `idempotency_key` blocks repeat submissions and machine tiles/alerts warn supervisors before sending a second technician.
- **Cuts wasted technician trips:** `NEEDS_CLARIFICATION` ensures machine, symptom, and status exist before dispatch; `EmbeddingGemma 2` surfaces matching past repairs inline.
- **Balances stockouts vs. tied-up cash:** Deterministic `days_of_cover` math flags both `CRITICAL_SHORTAGE` (prevents emergency waits) and `EXCESS_STOCK` (`> 90` days cover), calculating recommended PO quantities and costs.
- **Protects margins under inflation:** Flags `HIGH`/`MODERATE` supplier hikes, monthly ₹ impact, and target-margin pass-through selling prices next to short spare parts.
- **Measures real downtime cost:** Uses exact UTC timestamps × **owner-configured** hourly INR rates (`Rate not set` until entered).
- **Cuts Sarvam AI API spend directly:**
  - Exact SHA-256 caching across Sarvam endpoints avoids paying twice for repeated calls (`50.0%` hit rate in `scripts/test_live_workflow.py`).
  - Live-verified switch to `sarvam-105b-conversations` for briefings cut reasoning tokens **`1,023 → 0`** (~94% fewer output tokens) and latency **`2,532ms → 412ms`** (~6× faster).
  - `sarvam-prism` classifies tickets and reviews with **`0` output tokens**.

---

## Why This Build Is Different (Engineering Discipline)

- **AI never computes money or stock math** — all financial formulas live in deterministic Python (`operations_math.py`, `command_center.py`).
- **AI never authorizes safety or approvals** — server-side RBAC (`403`) and state machine (`409`) enforce human control, with non-safety disclaimers on every Prism classification.
- **Graceful fallbacks everywhere** — manual reporting, text fallback for TTS, keyword fallback for embeddings, and deterministic summaries if an API is down.
- **Honest data policy** — demo rows load only via the explicit `Load Demo Sample Data` button (`DEMO SAMPLE DATA`); zero fabricated savings or fake testimonials.
- **Verified against real live APIs** — caught and fixed `saaras:v4` JSON-array `keyterms` encoding, `sarvam-105b` reasoning-budget exhaustion, and `sarvam-vision-v1` singular `"result"` key (`35/35` pytest passing, plus live browser verification on local & Vercel production).
- **Hardened multi-factory isolation & API protection** — auth + sliding-window rate limiting on `/api/v1/ai/*` and `/auth/login`, `fid`/`role` token claim cross-checks, strict `factory_id` scoping across `/ops/*`, `/command-center`, and `/mfg-intel/*`, atomic `parts_used` stock checks with `SEND_BACK` reversal, and deduplicated PO exposure.

> Full breakdown: [docs/product/USE_CASE_AND_VALUE.md](docs/product/USE_CASE_AND_VALUE.md)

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

### Manufacturing Intelligence Hub — 6 Structured Tools (`/api/v1/mfg-intel`)
Available to **Factory Admin** and **Line Supervisor** under **`Intelligence Hub (6 Tools)`**:

| # | Tool | Endpoint | What It Does | Safety / Honesty Boundary |
| :- | :--- | :--- | :--- | :--- |
| 1 | **Connected 6-Dept Impact Report** | `GET /api/v1/mfg-intel/impact-report` (`?machine_code=`) | Unified breakdown view across **Maintenance, Inventory, Procurement, Production, Finance, and Customer Operations** with deduplicated PO exposure & coordinated actions. | Computed strictly from live factory-scoped records; zero fabricated estimates. |
| 2 | **Early Warning Intelligence** | `GET /api/v1/mfg-intel/early-warnings` | Detects recurring symptoms, recurring Prism categories, shortening inter-breakdown intervals, and repeated spare-part consumption on a machine. | Historical-pattern risk detection only — **NOT** real-time sensor failure prediction. |
| 3 | **Factory Memory Engine** | `POST /api/v1/mfg-intel/memory/ask` | Semantic recall across past breakdown reports, technician repair notes, digitized manuals, and spare-part records (`EmbeddingGemma 2`, keyword fallback). Live verified (`1168ms`). | Cites source IDs, resolutions & parts used; falls back cleanly if embeddings fail. |
| 4 | **Cost Consequence Simulator** | `POST /api/v1/mfg-intel/simulate` | Side-by-side comparison of **Wait for existing supplier**, **Alternative supplier**, and **Reroute to another available machine** using owner-supplied quotes and configured downtime rates. | Deterministic Python math; flags missing assumptions instead of inventing prices or rates. |
| 5 | **Multilingual Factory Copilot** | `POST /api/v1/mfg-intel/copilot` | Voice (`Saaras v4`) or text (`EN`/`HI`/`KN`) Q&A routed to safe read-only tools (`top_downtime_machines`, `low_stock_parts`, `financial_impact`, `early_warnings`, `shift_briefing`, `factory_memory`, `connected_impact`) with optional `Bulbul v4-flash` audio. Live verified (`429ms` + `0:29` audio). | Read-only + RBAC tool gating (Operators blocked from financial/executive tools); never modifies records or approves work. |
| 6 | **Action Dispatch Pack** | `POST /api/v1/mfg-intel/action-pack` | Generates 3 copy-ready operational drafts from live factory state: **Vendor Emergency RFQ**, **Customer Delay Heads-Up**, and **Shift-to-Shift Handover Card** translated via `Mayura v1` (`EN`/`HI`/`KN`) + optional `Bulbul v4-flash` handover voice note. | Human review required — never auto-sends external messages or invents prices/ETAs. |

### Production Recovery, Quality Holds & Pre-Breakdown Warnings (`/api/v1/ops-recovery`)
Available under **`Recovery & Quality`** (**Factory Admin** & **Line Supervisor** get all 5 tabs; **Operator** gets voice/text **Pre-Breakdown Warning Log**):

| # | Capability | Endpoints | What It Solves |
| :- | :--- | :--- | :--- |
| 1 | **Production Recovery Coordinator** *(P1)* | `GET/POST /recovery`, `POST /recovery/{id}/blockers`, `PATCH .../blockers/{bid}`, `POST /recovery/{id}/resume` | Tracks **repair completion separately from production resumption**; blocks early resume when `MATERIAL`/`TOOLING`/`INSPECTION`/`OPERATOR`/`APPROVAL` blockers are open; computes `repair_duration_minutes`, `post_repair_recovery_delay_minutes`, and `total_breakdown_to_recovery_minutes`. |
| 2 | **Quality Hold & Release Intelligence** | `GET/POST /quality-holds`, `PATCH /quality-holds/{id}`, `POST .../release` | Tracks inspected / accepted / rework / rejected quantities, required inspection docs checklist, automatic `missing_docs` detection, and **blocks release (HTTP 409)** until all docs are complete & authorized personnel approve. |
| 3 | **Unified Factory Operations Intelligence** | `GET /unified-report` | Connects machine availability, open recovery blockers, quality holds, recurring stoppage categories, and planned vs. actual available minutes with evidence IDs. |
| 4 | **Factory Knowledge Intelligence** | `POST /knowledge-investigate` | Searches breakdowns by symptom, retrieves corrective actions, manual references, repeated failure counts, and source-cited investigation summaries. |
| 5 | **Operational Warning Intelligence** | `GET/POST /observations`, `POST /observations/{id}/create-inspection` | Voice/text pre-breakdown operator observations (sound, vibration, temp, performance, leak), repeat-pattern detection, historical comparison, and 1-click conversion into a human-reviewed inspection request. **Not sensor-based predictive maintenance.** |

---

## Sarvam AI Integration (7 Verified Products)

| Product | Model ID | Role in FactoryPilot AI | Verification Status |
| :--- | :--- | :--- | :--- |
| **Saaras** | `saaras:v4` | Multilingual voice reporting with machine `keyterms` (JSON array string) | Live verified (`916ms`) |
| **Sarvam 105B** | `sarvam-105b` / `sarvam-105b-conversations` | Structured extraction, clarification detection, executive insights & 6 PM briefings | Live verified (`412ms–1419ms`, `0` reasoning tokens on `-conversations`) |
| **Bulbul** | `bulbul:v4-flash` | Spoken operator confirmations & management handover briefings (with text fallback) | Live verified (`985ms–1193ms`) |
| **EmbeddingGemma 2** | `embeddinggemma-2` | Semantic retrieval across past breakdowns & digitized manuals (`768-dim`, keyword fallback) | Live verified (`626ms–687ms`) |
| **Sarvam Vision** | `sarvam-vision-v1` | Async Document AI for CNC manuals, schedules, checklists & spare parts (`/doc-ai/v1/job/*`) | Live verified (`1114ms` submit, `4.6s` total) |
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
│   ├── api/                 # auth, machines, work_orders, analytics, command_center, manufacturing_intel, ops_recovery, intelligence, operations_intel, ai
│   ├── core/                # config, logging, security (scrypt + HMAC JWT), rate_limit
│   ├── integrations/sarvam/ # client, errors, stt, llm, tts, vision, embeddings, translate, prism
│   ├── repositories/        # in-memory store (swap-ready for PostgreSQL)
│   ├── schemas/             # strict Pydantic v2 models (domain, ai, intelligence, operations_intel, manufacturing_intel, ops_recovery)
│   ├── services/            # command_center, impact_report, early_warnings, factory_memory, cost_simulator, copilot, action_pack, ops_recovery, cost_saver, operations_math
│   ├── workflows/           # backend-enforced work-order state machine
│   └── tests/               # Pytest unit & integration tests (35 passing)
├── frontend/src/
│   ├── app/                 # App shell, Role Entry, EN/HI/KN switcher, QR deep-link
│   ├── components/          # VoiceRecorder, SmartAssistStrip, ShiftBriefingCard, MachineQRModal
│   └── features/            # operator, supervisor, technician, admin, manufacturing-intel (6-Tool Hub), ops-recovery (5-Tab Suite), intelligence
├── docs/                    # PRD, architecture, Sarvam spec, testing, security, hackathon checklists
├── scripts/                 # test_sarvam_api.py, test_live_workflow.py
└── docker-compose.yml
```

---

## How to Run (Step-by-Step)

### Prerequisites
- **Python 3.11+** (recommended: [`uv`](https://docs.astral.sh/uv/))
- **Node.js 20+** and `npm`
- **Sarvam AI API key** *(optional — app runs in manual mode without a key)* from https://indus.sarvam.ai/key-management
- **Docker** *(optional, for containerized run)*

### 1. Clone & Configure Environment
```bash
git clone https://github.com/TharunTR/factorypilot-ai.git
cd factorypilot-ai
```

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

Open `.env` and set `SARVAM_API_KEY=<your_key>` (never commit `.env`). Leave it blank if you only want to explore manual workflows.

### 2. Start Backend (FastAPI — Terminal 1)
**Windows (PowerShell):**
```powershell
cd backend
uv venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

**macOS / Linux:**
```bash
cd backend
uv venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Health check: `http://127.0.0.1:8000/health`
- Readiness check: `http://127.0.0.1:8000/ready`
- Swagger API docs: `http://127.0.0.1:8000/docs`

### 3. Start Frontend (React + Vite — Terminal 2)
```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

### 4. Open & Try the Connected Workflow
- **Main app:** `http://127.0.0.1:5173/`
- **QR Scan Mode demo (`CNC-04`):** `http://127.0.0.1:5173/?machine=CNC-04`

Click any station card on the **Select Your Station** screen (seeded demo password: `factorypilot-demo`, override with `DEMO_USER_PASSWORD` in `.env`):

| Role | Seeded Email | What to Try |
| :--- | :--- | :--- |
| **Operator** | `operator@demo.factory` | Scan QR link, tap mic (or type), review transcript, clarify, submit |
| **Supervisor** | `supervisor@demo.factory` | Review Original vs. AI, use inline **Smart Assist** (Prism + Mayura + EmbeddingGemma 2), approve, assign, verify & close, or open **Intelligence Hub (5 Tools)** |
| **Technician** | `technician@demo.factory` | Accept job, translate report, log progress, submit repair with `parts_used` |
| **Factory Admin** | `admin@demo.factory` | Click **Load Demo Sample Data** on **Command Center**, then explore **Intelligence Hub (5 Tools)** (6-Dept Impact, Early Warnings, Factory Memory, Cost Simulator, Factory Copilot), **6:00 PM Spoken Briefing**, **CSV export**, and **Print QR** |

*(Note: Storage is currently in-memory — restarting the backend resets session records cleanly.)*

### 5. Run Automated Tests, Lint & Build
**Windows (PowerShell):**
```powershell
cd backend
.venv\Scripts\ruff.exe check app ..\scripts
.venv\Scripts\pytest.exe

cd ..\frontend
npm run typecheck
npm run build
```

**macOS / Linux:**
```bash
cd backend && .venv/bin/ruff check app ../scripts && .venv/bin/pytest
cd ../frontend && npm run typecheck && npm run build
```

### 6. Run Live Sarvam AI Smoke Tests (requires `SARVAM_API_KEY` in `.env`)
```bash
# Test Sarvam 105B + Bulbul v4-flash (and optional <=30s audio for Saaras v4)
backend/.venv/Scripts/python.exe scripts/test_sarvam_api.py --save-tts data/test_bulbul.wav
backend/.venv/Scripts/python.exe scripts/test_sarvam_api.py --audio data/test_bulbul.wav

# Test full E2E breakdown workflow + exact-hash AI caching + downtime INR math
backend/.venv/Scripts/python.exe scripts/test_live_workflow.py
```

### 7. Run with Docker Compose (Optional)
```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000` (`http://localhost:8000/docs`)

---

## Key Documentation
- [Use Case, Differentiation & Cost-Saving Value](docs/product/USE_CASE_AND_VALUE.md)
- [Product Requirements](docs/product/PRODUCT_REQUIREMENTS.md)
- [Sarvam Integration Spec](docs/integrations/SARVAM_INTEGRATION_SPEC.md)
- [System Architecture](docs/architecture/ARCHITECTURE.md)
- [Testing Log](docs/testing/TESTING.md)
- [Development Status](docs/DEVELOPMENT_STATUS.md)
- [Security Baseline](docs/security/SECURITY.md)
- [Deployment Guide](docs/deployment/DEPLOYMENT.md)
- [Hackathon Rules](docs/hackathon/SARVAM_HACKATHON_RULES.md)
