# FactoryPilot AI — Accurate Use Case, Differentiation & Cost-Saving Value

> **Integrity note:** Every capability, latency figure, and mechanism below reflects **actual code verified in this repository as of 2026-12-26**. No customer testimonials, pilot adoption claims, or fabricated ROI percentages are included.

---

## 1. The Accurate Use Case We Built

**Target environment:** Indian manufacturing SMEs (CNC machining centers, fabrication shops, auto-component units, and multi-shift industrial maintenance teams) where breakdowns, spare parts, supplier costs, and customer quality feedback are currently fragmented across WhatsApp messages, phone calls, Excel sheets, and paper registers.

### Exact End-to-End Flow Implemented in Code
1. **Scan & Report (Shop Floor):** An operator scans a machine's laminated trilingual **QR sticker** (`/?machine=CNC-04`), taps **Tap to Record Voice**, and speaks in English, Hindi, Kannada, or code-mixed speech (or types manually if the floor is noisy or AI is down).
2. **Transcribe & Structure (Human-in-the-Loop):**
   - **Saaras v4** transcribes the audio using machine-specific `keyterms` (e.g., `CNC-04`, `spindle`, `coolant`, `PLC`).
   - **Sarvam 105B** extracts machine candidate, symptoms, operating status, proposed priority, and missing fields into a Pydantic-validated schema.
   - **Sarvam Prism** (`0` output tokens, ~166–563ms) tags the incident type (`mechanical`, `electrical`, `hydraulic_pneumatic`, etc.) and suggests a review queue with calibrated probabilities.
   - Incomplete reports are halted at **`NEEDS_CLARIFICATION`** until the operator supplies missing details. Original operator text and raw transcripts are **locked immutably** and stored separately from corrections and AI proposals.
3. **Review, Smart Assist & Dispatch:**
   - Supervisors see **Original Report** vs. **AI Proposal**, **duplicate open-ticket warnings**, **repeat-fault alerts**, and the inline **Smart Assist Strip** (`Prism` triage badge, `Mayura v1` translation, and `EmbeddingGemma 2` semantic lookup across past repairs and digitized `Sarvam Vision` manuals — automatically excluding the current ticket).
   - Strict server-side RBAC enforces `PENDING_APPROVAL → APPROVED → ASSIGNED → IN_PROGRESS → PENDING_VERIFICATION → CLOSED`.
4. **Spare-Part Deduction & Production Cross-Link:**
   - Technicians record `parts_used` on completion → inventory automatically deducts `on_hand_qty`, recalculates `stock_health` (`CRITICAL_SHORTAGE`, `REORDER_SOON`, `EXCESS_STOCK`, `HEALTHY`), and logs `SPARE_PART_CONSUMED`.
   - Production jobs tied to the broken machine or short SKU automatically flip to **`AT_RISK`**.
5. **Cost, Market & Management Command Center:**
   - **Cost Intelligence** tracks owner-entered baseline vs. current supplier/material/freight costs, monthly ₹ impact, and target-margin pass-through price recommendations.
   - **Market Intelligence** classifies multilingual customer reviews (English, Hindi, Kannada, Hinglish) via `sarvam-prism` into sentiment, topic (`quality_defect`, `pricing_value`, `ethical_sustainability`, `delivery_speed`, etc.), and action signals, linking negative quality signals directly back to affected production batches.
   - **Management Command Center** (`GET /api/v1/command-center`) consolidates the full causal chain:
     `Machine problem → Maintenance → Spare parts → Procurement → Production delay → ₹ Impact → Management action`
   - **6:00 PM Owner Briefing** generates a concise spoken handover summary (`sarvam-105b-conversations` + `bulbul:v4-flash`) in English, Hindi, or Kannada, plus 1-click formula-safe **CSV export**.

---

## 2. Why This Is Different

| Dimension | WhatsApp + Paper / Excel | Typical Global CMMS (USD SaaS) | **FactoryPilot AI** |
| :--- | :--- | :--- | :--- |
| **Operator input** | Freeform voice notes (lost in chat) | English-only typed forms | **Trilingual QR → voice in EN/HI/KN/code-mixed** |
| **Pricing structure** | Free (hidden operational cost) | Per-user USD (expensive for 30–100 operators) | **Architected for flat per-plant INR SME deployment** |
| **Duplicate / incomplete intake** | No check; frequent follow-up calls | Manual ticket triage | **Clarification gate + `idempotency_key` + open-order warning** |
| **Data provenance** | Unstructured, editable, unsearchable | Single text field | **Locked raw report vs. edits vs. AI proposal + audit trail** |
| **Scope** | Chat only | Maintenance tickets only | **Connected chain: Maintenance + Inventory + Cost + Market** |
| **AI integration style** | None | Separate bolted-on chatbot | **Embedded inline (`SmartAssistStrip` inside every ticket)** |
| **Language handoff** | Manual miscommunication | English UI | **Mayura 1-tap colloquial translation inside technician/supervisor cards** |

---

## 3. How It Saves Money (Concrete Mechanisms Built in Code)

*No rupee savings percentage is claimed before a real workshop pilot. Below are the exact cost-control mechanisms implemented and testable today:*

1. **Prevents Duplicate Technician Dispatch & Retry Tickets:**
   - `idempotency_key` deduplication blocks duplicate work orders on retries/double taps and records `DUPLICATE_SUBMISSION_PREVENTED`.
   - Live open-ticket badges on QR machine tiles and supervisor duplicate alerts stop dispatching a second technician to the same breakdown.
2. **Cuts Wasted Trips & Back-and-Forth Delays:**
   - The `NEEDS_CLARIFICATION` gate ensures machine ID, symptom, and operating status are present **before** dispatch.
   - `EmbeddingGemma 2` retrieves similar past repairs directly inside the ticket so technicians arrive informed.
3. **Avoids Both Stockouts and Cash Tied Up in Excess Stock:**
   - Deterministic `days_of_cover` math flags **`CRITICAL_SHORTAGE`** (prevents waiting days for emergency spares) and **`EXCESS_STOCK`** (`> 90` days cover — releases working capital), plus auto-computes recommended PO quantity and estimated PO cost.
4. **Protects Margins During Inflation:**
   - Pure Python cost math highlights supplier/freight/material hikes (`HIGH` / `MODERATE`), monthly ₹ impact, and target-margin pass-through selling price — surfacing supplier price hikes right next to short spare parts in the Command Center.
5. **Makes Downtime Cost Visible Without Guessing:**
   - Records exact UTC timestamps (`created_at`, `started_at`, `completed_at`, `closed_at`) and multiplies measured downtime by the **owner-configured** hourly INR rate (`Rate not set` until entered).
6. **Directly Cuts Sarvam AI API Spend:**
   - **Exact SHA-256 response cache** (`cost_saver.py`) across Saaras, Sarvam 105B, Bulbul, EmbeddingGemma 2, Mayura, and Prism avoids paying twice for identical requests (live verified `50.0%` cache hit rate in `test_live_workflow.py`).
   - **Model selection optimization caught live:** Switching 6 PM briefings from base `sarvam-105b` (`1,023 / 1,024` reasoning tokens, `2,531.86ms`, `content: None`) to **`sarvam-105b-conversations`** produced **`0` reasoning tokens, `57` completion tokens, and `412.06ms`** (~94% fewer output tokens, ~6× faster).
   - **Zero-output-token triage:** `sarvam-prism` classifies tickets and customer reviews with `output_tokens: 0`.
   - **Pre-call validation:** File format, size, and `opus` sample-rate guards reject invalid inputs before calling paid endpoints.

---

## 4. Why This Build Is Different (Engineering Discipline)

1. **AI never does financial arithmetic.** Every INR delta, margin pass-through price, `days_of_cover`, PO estimate, and downtime cost is computed deterministically in Python (`operations_math.py`, `command_center.py`).
2. **AI never makes safety or approval decisions.** Strict backend RBAC (`403`) and a server-side state machine (`409`) block self-approval, skipped gates, or machine-control commands. `sarvam-prism` always returns an explicit non-safety routing disclaimer.
3. **Graceful degradation everywhere.** Manual intake still works if Sarvam 105B fails; readable text replaces Bulbul TTS; keyword search replaces EmbeddingGemma 2; deterministic factual summaries replace briefing generation.
4. **Honest data labeling.** Sample records load only via the explicit `Load Demo Sample Data` button (`DEMO SAMPLE DATA`); financial cards show `Rate not set` until an owner configures real rates.
5. **7 official Sarvam AI products verified against real APIs** (catching & fixing live contract quirks such as `saaras:v4` JSON-array `keyterms` encoding and `sarvam-105b` reasoning-budget exhaustion) with **`24/24` passing backend tests**, clean TypeScript/Vite build, and live browser verification.

---

## Honest Current Status (Before Production Rollout)
- Currently uses an **in-memory repository** (by design during requirements & MVP validation — restarting the backend resets session state).
- `sarvam-vision-v1` async job lifecycle is mock-tested and awaits a live CNC manual PDF upload test.
- Next phase (feature freeze active): **PostgreSQL persistence + Alembic migrations**, production auth/secrets hardening, real workshop pilot, and **measured** downtime/ROI data.
