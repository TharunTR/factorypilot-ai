# FactoryPilot AI

AI-powered industrial operations coordination platform for Indian manufacturing SMEs.

**Initial Workflow:** Machine breakdown reporting and maintenance coordination (Breakdown-to-Resolution).  
**AI Platform:** Sarvam AI (`saaras:v4`, `sarvam-105b`, `bulbul:v4-flash`) — *scheduled for Milestone 4*.  
**Hackathon:** Sarvam Year-End Hackathon (Dec 25–30, 2026) — Target Track: Open Initiative *(pending participant dashboard confirmation)*.

> **Current Status:** **Requirements & Database-Free MVP Phase** — initial iteration uses a clean in-memory repository layer (no database required yet) so core breakdown-to-resolution workflows and Sarvam AI integrations come first. SQLite / PostgreSQL persistence is deferred to a later milestone.

---

## Architecture Overview

Modular monolith designed for reliability, auditability, and future multi-factory commercial deployment:

- **Frontend:** React, TypeScript, Vite, Tailwind CSS (`frontend/`)
- **Backend:** Python 3.11+, FastAPI, Pydantic v2 (`backend/`)
- **Storage (Current Phase):** Swappable in-memory repository layer *(SQLite / PostgreSQL deferred until requirements are validated)*
- **AI Platform (M4):** Provider-abstracted Sarvam AI integrations:
  - **Saaras (`saaras:v4`)** — multilingual operator voice transcription with keyterm prompting
  - **Sarvam 105B (`sarvam-105b`)** — structured extraction, missing-field detection, clarification questions (human-in-the-loop)
  - **Bulbul (`bulbul:v4-flash`)** — spoken confirmation and status read-backs with text fallback

Safety boundary: FactoryPilot AI **never** directly controls machinery, **never** declares equipment safe using AI, and **never** lets an LLM bypass authentication, RBAC, factory isolation, or human approval.

---

## Repository Structure

```text
factorypilot-ai/
├── backend/
│   ├── app/
│   │   ├── api/            # Versioned FastAPI routes (/health, /ready, /api/v1)
│   │   ├── core/           # Configuration, database engine/session, logging
│   │   ├── models/         # SQLAlchemy ORM models (M2)
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   ├── repositories/   # Persistence layer (M2)
│   │   ├── services/       # Business logic (M2–M3)
│   │   ├── integrations/
│   │   │   └── sarvam/     # Provider interfaces & Sarvam AI adapters (M4)
│   │   ├── agents/         # Controlled AI agent orchestrator (M4)
│   │   ├── workflows/      # Work-order state machine (M2)
│   │   ├── audit/          # Immutable audit event logging (M2)
│   │   └── tests/          # Pytest unit & integration tests
│   ├── alembic/            # Database migrations (M2)
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── app/            # App shell & routing
│   │   ├── components/     # Shared UI components
│   │   ├── features/       # authentication, operator, supervisor, technician, maintenance, machines, reports
│   │   ├── services/       # Typed API client
│   │   ├── hooks/
│   │   ├── types/
│   │   └── utils/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docs/
│   ├── product/
│   ├── architecture/
│   ├── database/
│   ├── integrations/
│   ├── security/
│   ├── testing/
│   ├── deployment/
│   ├── development/
│   ├── hackathon/
│   └── DEVELOPMENT_STATUS.md
├── scripts/
├── docker-compose.yml
├── .env.example
└── .gitignore
```

---

## Quick Start (Local Development)

### 1. Configure Environment

```bash
cp .env.example .env
```

Fill in real secrets locally. Never commit `.env`.

### 2. Run with Docker Compose

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Health check: `http://localhost:8000/health`
- Readiness check (reports `storage_mode: in_memory`, `database: deferred`): `http://localhost:8000/ready`
- OpenAPI docs: `http://localhost:8000/docs`

### 3. Run Backend Locally (without Docker)

```bash
cd backend
uv venv --python 3.12
uv pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

Run tests:

```bash
cd backend
pytest
```

### 4. Run Frontend Locally (without Docker)

```bash
cd frontend
npm install
npm run dev
```

Frontend dev server: `http://localhost:5173`

Build & type-check:

```bash
cd frontend
npm run typecheck
npm run build
```

---

## Documentation Index

- [Development Status](docs/DEVELOPMENT_STATUS.md)
- [Product Requirements](docs/product/PRODUCT_REQUIREMENTS.md)
- [Problem Research](docs/product/PROBLEM_RESEARCH.md)
- [Competitor Analysis](docs/product/COMPETITOR_ANALYSIS.md)
- [Customer Discovery](docs/product/CUSTOMER_DISCOVERY.md)
- [System Architecture](docs/architecture/ARCHITECTURE.md)
- [Agent Architecture](docs/architecture/AGENT_ARCHITECTURE.md)
- [Database Design](docs/database/DATABASE_DESIGN.md)
- [Sarvam Integration Spec](docs/integrations/SARVAM_INTEGRATION_SPEC.md)
- [Security](docs/security/SECURITY.md)
- [Testing](docs/testing/TESTING.md)
- [AI Evaluation](docs/testing/AI_EVALUATION.md)
- [Deployment](docs/deployment/DEPLOYMENT.md)
- [Antigravity Setup](docs/development/ANTIGRAVITY_SETUP.md)
- [Hackathon Rules](docs/hackathon/SARVAM_HACKATHON_RULES.md)
- [Daily Hackathon Checklist](docs/hackathon/DAILY_HACKATHON_CHECKLIST.md)
- [Submission Checklist](docs/hackathon/SUBMISSION_CHECKLIST.md)
