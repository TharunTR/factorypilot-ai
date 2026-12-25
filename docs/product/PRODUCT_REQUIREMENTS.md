# Product Requirements Document (PRD) — FactoryPilot AI

**Version:** 1.0 (Database-Free MVP Phase)  
**Date:** 2026-12-25  
**Product:** FactoryPilot AI — Industrial Operations Coordination Platform  
**Initial Use Case:** Machine Breakdown Reporting & Maintenance Coordination  
**Target Market:** Indian manufacturing SMEs (CNC machining, fabrication, auto-component units)  
**AI Platform:** Sarvam AI (`saaras:v4`, `sarvam-105b`, `bulbul:v4-flash`)  
**Persistence Decision (Current Phase):** **No database yet** — initial MVP uses a clean, swappable **in-memory store** behind repository interfaces so all core requirements, workflows, and Sarvam AI integrations can be built, tested, and demonstrated fast. Persistent SQLite/PostgreSQL storage will be added in a subsequent milestone once core requirements are validated.

---

## 1. Product Vision & Scope

Convert unstructured shop-floor communication (voice notes, informal text in English, Hindi, Kannada, and code-mixed speech) into **structured, human-verified, traceable, and accountable maintenance work orders**.

### In Scope (MVP — Breakdown-to-Resolution)
- Role-based workflows for **Operator**, **Supervisor**, **Technician**, and **Factory Admin** (demo/session auth with backend role checks; no external IdP yet).
- **In-memory seeded factory & machine registry** (with `keyterms` for Saaras v4).
- **Voice & text breakdown reporting** with manual fallback when AI services fail.
- **Saaras v4 transcription** + raw transcript preservation + manual operator correction.
- **Sarvam 105B structured extraction** + schema validation + missing-field detection + clarification loop.
- **Human-in-the-loop state machine** (`DRAFT` → `NEEDS_CLARIFICATION` → `SUBMITTED` → `PENDING_APPROVAL` → `APPROVED` / `REJECTED` → `ASSIGNED` → `IN_PROGRESS` → `PENDING_VERIFICATION` → `CLOSED` / `CANCELLED`).
- **Technician execution** (accept, progress updates, work performed notes, completion request).
- **Supervisor verification & closure** + complete in-memory maintenance history & audit timeline.
- **Bulbul v4-flash spoken confirmation & status summary** with full text fallback.
- **Responsive UI** (mobile-first Operator/Technician, desktop Supervisor/Admin).

### Explicitly Out of Scope (Deferred)
- **Database persistence** (SQLite / PostgreSQL / Alembic migrations — deferred until after requirements validation).
- Preventive maintenance schedules & calendars (V2).
- Spare parts inventory & procurement (V2/V3).
- WhatsApp / Telegram bot integration (V2).
- Offline-first sync queue (V2).
- Direct CNC / PLC machine control or sensor/IoT telemetry (never in MVP).
- ERP integrations & multi-factory SaaS billing (V3+).

---

## 2. User Roles & Permissions Matrix (Backend-Enforced)

| Capability | OPERATOR | SUPERVISOR | TECHNICIAN | FACTORY_ADMIN |
| :--- | :---: | :---: | :---: | :---: |
| Create voice / text breakdown report | Yes | No | No | No |
| Edit/correct own raw transcript (keeps original) | Yes | No | No | No |
| Answer clarification questions & confirm draft | Yes | No | No | No |
| View factory breakdown reports / history | Own reports | Yes (all) | Assigned | Yes (all) |
| Review AI extraction vs. original report | Own draft | Yes | Assigned | Yes |
| Edit structured fields during review | Draft only | Yes | No | No |
| Approve / Reject / Request clarification | No | Yes | No | No |
| Assign / reassign technician | No | Yes | No | Yes |
| Accept task, log progress, request completion | No | No | Assigned only | No |
| Verify repair & close work order | No | Yes | No | No |
| Cancel open work order | Own draft/clarification | Yes | No | Yes |
| Manage machines & users (in-memory) | No | Read | Read | Yes |
| View audit event log | No | Work order scope | No | Yes (all) |

*All actions validate user role, factory ownership (`factory_id`), and current work-order state on the backend.*

---

## 3. Functional Requirements (FR)

### A. Identity & Factory Context (No DB)
- **FR-01:** Provide simple signed token authentication (JWT or HMAC session token) backed by an in-memory seeded user directory covering all 4 roles (`OPERATOR`, `SUPERVISOR`, `TECHNICIAN`, `FACTORY_ADMIN`) in one default factory (`FAC-01`). Password hashing applies even for seeded accounts.
- **FR-02:** Allow `FACTORY_ADMIN` to view, add, and update machines in-memory (`machine_code`, `name`, `category`, `location_zone`, `status`, `keyterms`).

### B. Operator Reporting & Intake
- **FR-03:** Operator can select a machine (or leave unknown so extraction/clarification catches it) and submit a breakdown report via **voice** or **text**.
- **FR-04:** Every submission accepts an `idempotency_key` so duplicate taps/retries return the existing work order instead of creating duplicates.
- **FR-05:** Audio uploads are validated for allowed format (`wav`, `mp3`, `m4a`, `ogg`, `webm`, `flac`, `aac`), max size (`<= 15 MB`), and max duration (`<= 30 s` for Saaras v4 REST API).
- **FR-06:** **Manual fallback:** If Sarvam API is unavailable, unconfigured, or times out, the operator can still type the report, enter symptoms/status directly, confirm, and submit a work order without blocking production.

### C. Sarvam AI Pipeline (Human-in-the-Loop)
- **FR-07 (Saaras v4 — STT):** Transcribe operator voice using `POST /speech-to-text` with `model="saaras:v4"`, `mode="codemix"` (configurable), auto language detection (or chosen language), and factory machine `keyterms` (max 50). Store `transcript_raw`, `language_code`, `language_probability`, and `request_id` immutably. Allow operator to record `transcript_corrected` without overwriting `transcript_raw`.
- **FR-08 (Sarvam 105B — Extraction & Clarification):** Call `POST /v2/chat/completions` (`model="sarvam-105b"`, `response_format=json_schema`, explicit handling of `reasoning_effort=None` / `content=None`) to extract:
  - `machine_code_candidate` (string | null)
  - `reported_symptoms` (string[])
  - `reported_operating_status` (`STOPPED` | `RUNNING_DEGRADED` | `INTERMITTENT` | `UNKNOWN`)
  - `context_notes` (string | null)
  - `proposed_priority` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`) — *proposal only, supervisor decides*
  - `missing_fields` (string[])
  - `clarification_questions` (string[])
  - `uncertainty_flags` (string[])
- **FR-09 (Schema Validation & Missing-Info Loop):** Validate every LLM response with Pydantic v2 and cross-check `machine_code_candidate` against the in-memory machine registry. If required fields (`machine_id`, `reported_symptoms`, `reported_operating_status`) are missing or ambiguous, transition to `NEEDS_CLARIFICATION` and return clear questions to the operator.
- **FR-10 (Controlled Agent Tools):** Limit AI-assisted actions to the explicit allowlist (`get_machine_details`, `check_open_work_orders`, `create_work_order_draft`, `request_supervisor_approval`, `assign_technician`, `update_work_progress`, `submit_completion`, `retrieve_maintenance_history`). The LLM never approves its own work, never closes tickets, and never accesses storage directly.
- **FR-11 (Bulbul v4-flash — TTS):** Synthesize spoken confirmation / read-back / status summary via `POST /text-to-speech` (`model="bulbul:v4-flash"`, matching BCP-47 `language_code`). Always return the exact text summary alongside audio so the UI falls back cleanly if TTS fails or is muted.

### D. Breakdown-to-Resolution Workflow
- **FR-12:** Operator reviews original report/transcript + AI-extracted fields (visually distinguished), answers any clarifications, and confirms to submit (`DRAFT` → `SUBMITTED` → `PENDING_APPROVAL`).
- **FR-13:** Supervisor views pending work orders side-by-side (**Original Report** vs. **AI-Extracted Proposal** vs. **Missing/Uncertainty Warnings**), may correct fields, and can:
  - **Approve** (`PENDING_APPROVAL` → `APPROVED`)
  - **Request Clarification** (`PENDING_APPROVAL` → `NEEDS_CLARIFICATION`) with reason
  - **Reject** (`PENDING_APPROVAL` → `REJECTED`) with reason
- **FR-14:** Supervisor assigns an approved work order to a technician (`APPROVED` → `ASSIGNED`), creating an assignment record.
- **FR-15:** Technician views assigned work orders, accepts (`ASSIGNED` → `IN_PROGRESS`), logs progress/activity notes, records `work_performed_summary`, and requests completion (`IN_PROGRESS` → `PENDING_VERIFICATION`).
- **FR-16:** Supervisor verifies completed work (`PENDING_VERIFICATION` → `CLOSED`) with verification notes, or sends back (`PENDING_VERIFICATION` → `IN_PROGRESS`) with reason.
- **FR-17:** Every state change appends an immutable `status_history` entry (`previous_state`, `new_state`, `actor_id`, `role`, `reason`, `timestamp_utc`) and an `audit_event`.
- **FR-18:** Searchable/filterable maintenance history view per machine, status, priority, and date (served from in-memory store in this phase).

---

## 4. Non-Functional Requirements (NFR)

- **NFR-01 (Data Integrity & Provenance):** Never overwrite `original_report_text`, `transcript_raw`, or `ai_extracted_json`. Keep human-corrected and supervisor-verified values separate.
- **NFR-02 (Safety):** Never send machine control commands. Never label a machine "safe to operate" via AI. Display clear uncertainty flags on low-confidence or ambiguous extractions.
- **NFR-03 (Security):** Never expose `SARVAM_API_KEY` or stack traces to clients. Validate all inputs via Pydantic v2. Enforce CORS allowlist, RBAC, and `factory_id` filtering on every endpoint.
- **NFR-04 (Resilience):** All Sarvam API calls use explicit timeouts and bounded retries (never retry `400/402/403/413/422`; exponential backoff on `429/503`). Manual reporting must stay 100% functional during AI outages.
- **NFR-05 (Usability & Responsiveness):** Usable on desktop, tablet, and mobile browsers with clear visual separation between *Original Input*, *AI Proposal*, and *Verified Data*. Zero fabricated metrics.
- **NFR-06 (Swap-Ready Persistence):** All state lives behind repository interfaces (`MachineRepository`, `WorkOrderRepository`, `AuditRepository`, `UserRepository`) so SQLite/PostgreSQL can be plugged in later without rewriting business logic or API routes.
- **NFR-07 (Observability):** Structured JSON logs with `X-Request-ID`, plus AI processing records (`model_id`, `request_id`, `latency_ms`, `status`, `error_code`).

---

## 5. Planned REST API Surface (`/api/v1`)

| Method & Path | Roles | Purpose |
| :--- | :--- | :--- |
| `GET /health`, `GET /ready`, `GET /api/v1/status` | Public | Liveness, storage mode (`in_memory`), Sarvam config status |
| `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | Public / Auth | Obtain session token & inspect current user/role |
| `GET /api/v1/machines`, `POST /api/v1/machines` | All / Admin | List & register machines (with Saaras `keyterms`) |
| `POST /api/v1/ai/transcribe` | Operator | Upload <=30s audio → Saaras v4 transcription |
| `POST /api/v1/ai/extract` | Operator | Run Sarvam 105B structured extraction + missing-field check |
| `POST /api/v1/ai/speak` | All Auth | Synthesize confirmation/summary via Bulbul v4-flash (with text fallback) |
| `POST /api/v1/work-orders` | Operator | Create draft work order (idempotent) |
| `GET /api/v1/work-orders`, `GET /api/v1/work-orders/{id}` | Role-scoped | List/filter history & inspect full record + timeline |
| `PATCH /api/v1/work-orders/{id}/transcript` | Operator | Save manual transcript correction |
| `POST /api/v1/work-orders/{id}/clarify` | Operator | Submit clarification answers |
| `POST /api/v1/work-orders/{id}/submit` | Operator | Confirm draft & submit for supervisor approval |
| `POST /api/v1/work-orders/{id}/review` | Supervisor | Approve / Reject / Request clarification |
| `POST /api/v1/work-orders/{id}/assign` | Supervisor / Admin | Assign approved work order to technician |
| `POST /api/v1/work-orders/{id}/accept` | Technician | Accept task & move to `IN_PROGRESS` |
| `POST /api/v1/work-orders/{id}/progress` | Technician | Log activity/progress update |
| `POST /api/v1/work-orders/{id}/complete` | Technician | Record work performed & request verification |
| `POST /api/v1/work-orders/{id}/verify` | Supervisor | Verify & close (or return to `IN_PROGRESS`) |
| `POST /api/v1/work-orders/{id}/cancel` | Op (draft) / Sup / Admin | Cancel work order with reason |
| `GET /api/v1/audit-events` | Admin / Sup | Inspect immutable audit trail |

---

## 6. Acceptance Criteria (Done Definition for MVP)

1. Complete end-to-end breakdown workflow passes via API tests AND UI across all 4 roles using the in-memory store (zero database required).
2. Original report text and raw Saaras transcript remain unchanged after operator corrections and supervisor edits.
3. Invalid state transitions (e.g., operator trying to approve, or technician trying to close) are rejected with `403` / `409`.
4. Duplicate submissions with the same `idempotency_key` return the original work order without duplication.
5. Incomplete report triggers `NEEDS_CLARIFICATION` with targeted questions.
6. All 3 Sarvam integrations (`saaras:v4`, `sarvam-105b`, `bulbul:v4-flash`) work when `SARVAM_API_KEY` is configured and degrade gracefully to manual mode when absent or failing.
7. Every test result, latency measurement, and evaluation score recorded in `docs/testing/` is actually executed and measured.

---

## 7. Open Questions for Project Owner
1. Confirm the **default factory demo machines & languages** you want seeded (e.g., CNC turning/milling machines + English, Hindi, Kannada).
2. Confirm whether we should proceed next with building **in-memory auth + machines + full breakdown-to-resolution backend & API tests** (zero DB), followed immediately by **Sarvam AI integration**.
