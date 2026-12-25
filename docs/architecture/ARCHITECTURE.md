# System Architecture — FactoryPilot AI

## Architectural Style
Modular monolith — avoids premature microservice complexity while maintaining strict separation of concerns.

## Layers
1. **Presentation:** React + TypeScript + Vite + Tailwind CSS (`frontend/`)
2. **API:** FastAPI REST routes under `/api/v1` (`backend/app/api/`)
3. **Authentication & Authorization:** JWT + RBAC + `factory_id` tenant isolation *(M2)*
4. **Business Logic:** Domain services (`backend/app/services/`) *(M2–M3)*
5. **Workflow State Machine:** Server-validated transitions (`backend/app/workflows/`) *(M2)*
6. **AI Integration:** Provider-abstracted adapters (`backend/app/integrations/sarvam/`) *(M4)*
7. **Agent Orchestration:** Controlled allowlisted tool calls (`backend/app/agents/`) *(M4)*
8. **Data Persistence:** Swappable in-memory repository layer in current phase *(SQLAlchemy 2.x + Alembic; SQLite/PostgreSQL deferred until requirements are validated)* (`backend/app/repositories/`)
9. **Audit Logging:** Append-only `audit_events` (`backend/app/audit/`) *(M2)*

## Implemented in M1
- FastAPI app factory with CORS, structured JSON logging, `X-Request-ID` middleware
- `/health`, `/ready` (reports `storage_mode: in_memory`, `database: deferred`), `/api/v1/status`
- React/TS/Vite/Tailwind shell fetching live backend readiness
- Docker Compose (`backend`, `frontend`) with healthchecks and audio volume (no DB container yet)
