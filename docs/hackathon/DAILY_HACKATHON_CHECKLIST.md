# Daily Hackathon Checklist

> Only record verified evidence. Never fabricate commits, API calls, social posts, or points.

## Day 1 — 2026-12-25
- **Git commit:** Pending initial commit
- **Features implemented:** Milestone 0 assessment; Milestone 1 DB-free scaffold; Milestone 2–3 in-memory RBAC (4 roles), machines with `keyterms` & configurable downtime rates, state machine, immutable audit log; **cost-saving features** (exact-hash AI cache, idempotency dedup, open-issue dispatch warning, repeat-fault tracking, measured downtime INR estimator); voice-first `EN`/`HI`/`KN` UI (`OperatorView`, `SupervisorView`, `TechnicianView`, `AdminView`); **Tier-1 upgrades** (trilingual printable QR stickers + `?machine=` deep-link, 6:00 PM spoken Shift Briefing via `sarvam-105b-conversations` + `bulbul:v4-flash`, formula-safe CSV export)
- **Sarvam APIs used in code:** `saaras:v4`, `sarvam-105b` / `sarvam-105b-conversations`, `bulbul:v4-flash` adapters, FastAPI routes, CLI smoke & E2E scripts, frontend voice/briefing/diagnostics UI — **all verified live on 2026-12-25**
- **Tests executed:** Backend `pytest` (`18 passed`), `ruff check app ../scripts` (passed), Frontend `npm run typecheck` + `npm run build` (`dist/` built in 2.82s); **Live Sarvam API round-trip, E2E workflow, and `sarvam-105b-conversations` briefing verified** (`412–1419ms`, `0` reasoning tokens vs `1,023/1,024` on base `sarvam-105b`); browser verification passed (`0` console/HTTP errors)
- **Demo evidence:** None yet
- **Remaining work:** M2 Core Backend, M3 Manual Workflow, M4 Sarvam AI integration, M5 UI, M6 Evaluation, M7 Deploy
- **Social post evidence:** None submitted (owner approval required)
- **Community contribution evidence:** None submitted

## Day 2 — 2026-12-26
- **Git commit:** Pending Day 2 commit
- **Features implemented:** Connected all 4 manufacturing pillars (**Maintenance**, **Inventory**, **Cost Intelligence**, **Market Intelligence**) into one **Management Command Center** (`/api/v1/command-center`, `CommandCenterView.tsx`) with `required_part_skus`, `parts_used` deduction on completion, supplier inflation alerts, `AT_RISK` production jobs, multilingual customer sentiment (`sarvam-prism`), unified `SmartAssistStrip` inside Supervisor & Technician tickets, reorganized `README.md`, and **feature freeze** declared
- **Sarvam APIs used in code:** All 7 products (`saaras:v4`, `sarvam-105b` / `sarvam-105b-conversations`, `bulbul:v4-flash`, `sarvam-vision-v1`, `embeddinggemma-2`, `mayura:v1`, `sarvam-prism`)
- **Tests executed:** `ruff check app ../scripts` clean, `pytest` (`24 passed, 1 warning in 11.09s`), frontend `typecheck` + `build` passed (`3.31s`); live verified `embeddinggemma-2`, `mayura:v1`, `sarvam-prism`, `sarvam-105b-conversations`, and full connected Command Center chain (`WO-5EC587EB` → `BRG-6205` → `PO-2026-104` → customer signals → ₹8,500 known exposure)
- **Demo evidence:** Browser screenshot verified (`0` console errors, `0` failed requests out of 38)
- **Remaining work:** Hardening (data accuracy, security/auth, reliability, PostgreSQL persistence), real PDF manual test for Vision, real workshop pilot, measured ROI, final submission before Dec 30 00:00 IST
- **Social post evidence:** None submitted (owner approval required)
- **Community contribution evidence:** None submitted
