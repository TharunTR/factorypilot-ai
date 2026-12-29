# Testing Strategy & Results

## M1 Baseline Tests
- `backend/app/tests/test_health.py` — verifies `/health`, `/ready` (`in_memory`, `database: deferred`), `/api/v1/status`, and `X-Request-ID` header — **3/3 passed (2026-12-25)**
- `backend/app/tests/test_sarvam.py` — mocked unit & API tests for `saaras:v4`, `sarvam-105b`, `bulbul:v4-flash`, retry policy (`429` vs `403`/`402`), `opus` sample-rate guard, empty `content` guard, and TTS text fallback — **10/10 passed (total 13/13, 2026-12-25)**
- `backend` lint: `ruff check app ../scripts` — **All checks passed (2026-12-25)**
- `backend` tests: `pytest` — **16 passed, 1 warning in 3.62s (2026-12-25)** (`test_health.py`, `test_sarvam.py`, `test_workflow_and_savings.py`)
- `frontend`: `npm run typecheck` and `npm run build` — **Passed; Vite production build 3.38s (2026-12-25)**
- **Live Sarvam E2E workflow & cost-saving test (`scripts/test_live_workflow.py`, 2026-12-25):**
  - `WO-30E819E0`: live `sarvam-105b` extraction (`12367.4ms` — variance noted vs `582–1793ms` earlier calls) → `DRAFT`, `CNC-04`
  - Duplicate `idempotency_key`: prevented (returned existing `WO-30E819E0`)
  - Second report `WO-61C639FA`: `ai_status=CACHE_HIT`, `cache_hit=True`, warned about open `WO-30E819E0`
  - Full RBAC lifecycle closed `WO-30E819E0` (`0.21m` measured duration × `₹1800/hr` = `₹6.30` estimated)
  - `bulbul:v4-flash`: call 1 `1193.42ms` (`cache_hit=False`) → call 2 `0.0ms` (`cache_hit=True`)
  - Summary: `dup_prevented=1`, `repeat_machines=[CNC-04: 2]`, `ai_live=2`, `ai_cached=2`, `cache_hit_rate=50.0%`
- **Day 2 verification (2026-12-26):**
  - `ruff check app ../scripts`: **All checks passed**
  - `pytest`: **21 passed, 1 warning in 7.84s** (added `test_intelligence.py` for Vision, Embeddings, Mayura, Prism + fallbacks)
  - `frontend`: `npm run typecheck` + `npm run build` — **Passed (`dist/` built in 11.27s)**
  - Live `embeddinggemma-2` semantic search: **`665.59ms`**, `CNC-04` (`0.8046`) > `HYD-PRESS-01` (`0.6642`) for `"spindle vibration problem"`
  - Live `mayura:v1` translation: **HI `919.69ms`**, **KN `1429.66ms`** (natural colloquial)
  - Live `sarvam-prism` classification: **`166.01ms` (`mechanical` 92.3%)** and **`319.47ms` (`hydraulic_pneumatic` 96.2% → `hydraulic_team`)**, `0` output tokens
  - `sarvam-vision-v1`: async job lifecycle mock-tested; live PDF upload pending sample CNC manual file
  - **Smart Assist & Executive Suite (2026-12-26):**
    - `ruff check app ../scripts`: **All checks passed**
    - `pytest`: **23 passed, 1 warning in 9.12s** (added `test_operations_intel.py` covering deterministic inflation/inventory math, RBAC, and live cross-linking between breakdowns + short SKUs → `AT_RISK` production job)
    - `frontend`: `npm run typecheck` + `npm run build` — **Passed (`dist/` built in 2.66s)**
    - Live `SmartAssistStrip` verified in browser on `WO-FD3F5298` (`mechanical 95% → mechanical_team`, Mayura Hindi `1476.53ms`, EmbeddingGemma 2 matched `WO-5E189075` at `85%`, `687.3ms`, excluding self)
    - Live Executive Suite verified in browser (`Inflation`: `11.2%`, `₹19,600/mo`; `Inventory & Job Risk`: `PO-2026-104` `AT_RISK` across `WO-AFED7744` + `BRG-6205` + `MAT-EN8-25`; `Trends`: `sarvam-prism` classified Hinglish/English reviews into `quality_defect 96%`, `ethical_sustainability 95%`, `pricing_value 48%`)
- **Live Sarvam API test (`scripts/test_sarvam_api.py --audio data/test_bulbul.wav`, 2026-12-25):**
  - `sarvam-105b`: **PASS** (`833.52ms`, `req=20261225_1064aeae-ce76-40c5-8ffc-a205ad153bcc`) — valid JSON extraction (`CNC-04`, `STOPPED`, `HIGH`)
  - `bulbul:v4-flash`: **PASS** (`984.79ms`, `req=20261225_52b6dccd-4315-4b77-aea2-89be9c26b405`) — `244668` base64 chars (wav)
  - `saaras:v4`: **PASS** (`916.23ms`, `req=20261225_66a2672f-730e-4dcd-b7dc-7074cb808893`, `lang=en-IN`) — transcribed `'Factory Pilot AI report received for CNC-04.'`
  - **Bug caught & fixed during live test:** `saaras:v4` requires `keyterms` as a single JSON array string (`json.dumps([...])`) instead of repeated form fields.

## Planned Test Suites (M2–M6)
- Work-order state machine transition matrix & idempotency
- RBAC & cross-factory isolation tests
- Manual E2E workflow tests
- Mocked + real Sarvam AI integration tests (including timeouts & 429/503 failures)
- Prompt injection & duplicate-report resistance tests

*Record only actually executed test results and measured outputs.*

## Day 3–4 Verification (2026-12-27 – 2026-12-28)
- **Step 1 Hardening + 5-Tool Manufacturing Intelligence Hub (`66f66d5`):**
  - `ruff check app ../scripts`: **All checks passed**
  - `pytest`: **31 passed, 1 warning in 22.54s** (added `test_step1_hardening.py`, `test_manufacturing_intel.py`, `conftest.py`)
  - Frontend `npm run typecheck` + `npm run build`: **Passed (`91 modules`, `3.08s`)**
  - Live browser check (`Sarvam Live`, 0 console errors, 0 HTTP failures across 50 requests):
    - `Factory Memory` (`embeddinggemma-2`): **`1168.24ms`**, ranked `BRG-6205` #1 (**66% match**)
    - `Cost Simulator`: Wait `₹80,850` vs Alt Supplier `₹18,600` vs Reroute `VMC-02` **`LOWEST EST. ₹5,500`**
    - `Multilingual Factory Copilot`: `low_stock_parts` via `sarvam-105b-conversations` in **`429.22ms`** + playable `0:29` `bulbul:v4-flash` audio
- **Live Sarvam Vision PDF + AI Eval Suite (`scripts/eval_ai_and_vision.py`, 2026-12-28):**
  - **`sarvam-vision-v1`:** **PASS** (`1114.01ms` submit, `4.6s` total, `pages_succeeded=1`) — **7/7 Sarvam AI products now live-verified!** Caught and fixed singular `"result"` key extraction bug in `backend/app/api/intelligence.py`.
  - **`sarvam-105b` (7 cases):** **7/7 passed** (`613ms–1203ms`, including EN/HI/KN/Hinglish/incomplete/unknown machine/prompt injection) — full nuances documented in [AI_EVALUATION.md](AI_EVALUATION.md).
  - **`sarvam-prism` (3 cases):** **3/3 passed** (`91.7%–95.8%` confidence, `409ms–557ms`).
- **Docker Compose config:** `docker compose config --quiet` passed (Docker daemon not running locally on Windows during check).

## Day 5 Verification (2026-12-29)
- **Production Recovery, Quality Holds, Unified Ops, Knowledge & Operator Warnings (`0199502`):**
  - `ruff check app ..\scripts`: **All checks passed**
  - `pytest`: **35/35 passed** *(initial run caught `model_copy` dict bug in `update_quality_hold`, fixed and re-verified via `test_ops_recovery.py` — `2 passed in 3.81s`)*
  - Frontend `npm run typecheck` + `npm run build`: **Passed (`92 modules`, `20.77s`)**
- **Live Vercel Services Production Verification (`https://factorypilot-ai-nu.vercel.app`, `dpl_7jGyjUzhzNf5LSqaUAqaUgJ7jVpT`):**
  - `GET /ready` → `{"status":"ready","storage_mode":"in_memory","database":"deferred","sarvam_configured":true}`
  - Header pill: **`Sarvam Live`** (green)
  - `POST /api/v1/ai/smoke-test` (`200`): `sarvam-105b` **PASS** (`953.1ms`, `machine=CNC-04, status=STOPPED, symptoms=1`), `bulbul:v4-flash` **PASS** (`2132.78ms`, `291708` base64 WAV chars), `saaras:v4` skipped (requires ≤30s audio upload)
  - `GET /api/v1/ops-recovery/unified-report?planned_minutes_per_machine=480` (`200`): 4 machine cards (`CNC-04`, `VMC-02`, `LATHE-01`, `HYD-PRESS-01` — `RUNNING`, `100% 480/480m`)
  - Console errors: **`0`** · HTTP 4xx/5xx responses: **`0`** (28 requests captured)
