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
