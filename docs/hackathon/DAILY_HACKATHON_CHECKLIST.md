# Daily Hackathon Checklist

> Only record verified evidence. Never fabricate commits, API calls, social posts, or points.

## Day 1 — 2026-12-25
- **Git commit:** `97c7ac7` (MVP foundation)
- **Features implemented:** Milestone 0 assessment; Milestone 1 DB-free scaffold; Milestone 2–3 in-memory RBAC (4 roles), machines with `keyterms` & configurable downtime rates, state machine, immutable audit log; **cost-saving features** (exact-hash AI cache, idempotency dedup, open-issue dispatch warning, repeat-fault tracking, measured downtime INR estimator); voice-first `EN`/`HI`/`KN` UI (`OperatorView`, `SupervisorView`, `TechnicianView`, `AdminView`); **Tier-1 upgrades** (trilingual printable QR stickers + `?machine=` deep-link, 6:00 PM spoken Shift Briefing via `sarvam-105b-conversations` + `bulbul:v4-flash`, formula-safe CSV export)
- **Sarvam APIs used in code:** `saaras:v4`, `sarvam-105b` / `sarvam-105b-conversations`, `bulbul:v4-flash` adapters, FastAPI routes, CLI smoke & E2E scripts, frontend voice/briefing/diagnostics UI — **all verified live on 2026-12-25**
- **Tests executed:** Backend `pytest` (`18 passed`), `ruff check app ../scripts` (passed), Frontend `npm run typecheck` + `npm run build` (`dist/` built in 2.82s); **Live Sarvam API round-trip, E2E workflow, and `sarvam-105b-conversations` briefing verified** (`412–1419ms`, `0` reasoning tokens vs `1,023/1,024` on base `sarvam-105b`); browser verification passed (`0` console/HTTP errors)
- **Demo evidence:** Local browser screenshots verified
- **Remaining work:** M6 Evaluation, M7 Deploy
- **Social post evidence:** None submitted (owner approval required)
- **Community contribution evidence:** None submitted

## Day 2 — 2026-12-26
- **Git commit:** `76982d2`, `87aba15`, `f481be2`, `71cee80`
- **Features implemented:** Connected all 4 manufacturing pillars (**Maintenance**, **Inventory**, **Cost Intelligence**, **Market Intelligence**) into one **Management Command Center** (`/api/v1/command-center`, `CommandCenterView.tsx`) with `required_part_skus`, `parts_used` deduction on completion, supplier inflation alerts, `AT_RISK` production jobs, multilingual customer sentiment (`sarvam-prism`), unified `SmartAssistStrip` inside Supervisor & Technician tickets, reorganized `README.md`, and Render/Vercel blueprints
- **Sarvam APIs used in code:** All 7 products (`saaras:v4`, `sarvam-105b` / `sarvam-105b-conversations`, `bulbul:v4-flash`, `sarvam-vision-v1`, `embeddinggemma-2`, `mayura:v1`, `sarvam-prism`)
- **Tests executed:** `ruff check app ../scripts` clean, `pytest` (`24 passed, 1 warning in 11.09s`), frontend `typecheck` + `build` passed (`3.31s`); live verified `embeddinggemma-2`, `mayura:v1`, `sarvam-prism`, `sarvam-105b-conversations`, and full connected Command Center chain
- **Demo evidence:** Browser screenshot verified (`0` console errors, `0` failed requests out of 38)
- **Remaining work:** Hardening, live Vision PDF test, live deploy, walkthrough video, final submission before Dec 30 00:00 IST
- **Social post evidence:** None submitted (owner approval required)
- **Community contribution evidence:** None submitted

## Day 3 — 2026-12-27
- **Git commit:** `66f66d5` (`feat: add 5-tool Manufacturing Intelligence Hub, harden auth/isolation, and update README`)
- **Features implemented:** Step 1 security & correctness hardening (auth + sliding-window rate limits on `/api/v1/ai/*` & `/auth/login`, token claim cross-checks, strict `factory_id` isolation across `/ops/*`, `/command-center`, and `/mfg-intel/*`, atomic `parts_used` stock checks + `SEND_BACK` reversal, deduplicated PO exposure, explicit priority preservation, SHA-256 embedding keys, configurable `sarvam-105b-conversations`); **5-Tool Manufacturing Intelligence Hub** (`/api/v1/mfg-intel`: 6-Dept Impact Report, Early Warnings, Factory Memory, Cost Consequence Simulator, Multilingual Factory Copilot)
- **Sarvam APIs used in code:** All 7 products
- **Tests executed:** `ruff check app ../scripts` clean, `pytest` (`31 passed, 1 warning in 22.54s`), frontend `typecheck` + `build` passed (`3.08s`); live browser verification (`0` console errors, `0` HTTP failures across 50 requests; `embeddinggemma-2` `1168.24ms`, `sarvam-105b-conversations` `429.22ms`, Bulbul `0:29` audio)
- **Demo evidence:** Browser screenshot verified (`final_step_26.png`)
- **Remaining work:** Live Vision PDF verification, AI eval suite, Render/Vercel public deployment, walkthrough video, final submission form
- **Social post evidence:** None submitted (owner approval required)
- **Community contribution evidence:** None submitted

## Day 4 — 2026-12-28
- **Git commit:** `2d735b3`, `5a36668` (plus live-URL doc update)
- **Features implemented:**
  - Live `sarvam-vision-v1` PDF evaluation + 10-case multilingual/safety AI eval (`scripts/eval_ai_and_vision.py`)
  - Fixed singular `"result"` payload key bug in `backend/app/api/intelligence.py`
  - **Action Dispatch Pack** (`POST /api/v1/mfg-intel/action-pack`, Tab 6 in Intelligence Hub): generates human-reviewed, copy-ready **Vendor Emergency RFQ**, **Customer Delay Heads-Up**, and **Shift-to-Shift Handover Card** from live factory records, translated via `mayura:v1` (`EN`/`HI`/`KN`) with optional `bulbul:v4-flash` handover audio — zero auto-sending, zero invented prices
  - Updated `AI_EVALUATION.md`, `TESTING.md`, `DEVELOPMENT_STATUS.md`, `README.md`, and created `DEMO_AND_SOCIAL_PACK.md`
- **Sarvam APIs used in code:** **7/7 products live-verified** (`sarvam-vision-v1` verified live on `job_id=01a2bd76-e3f7-72a0-9057-f49e6d0195f5`, `1114.01ms` submit / `4.6s` total)
- **Tests executed:** `scripts/eval_ai_and_vision.py` (Vision PASS, 105B 7/7, Prism 3/3), `docker compose config --quiet` passed; final `ruff`, `pytest`, and frontend build run next
- **Demo evidence:** Live public **Vercel Services** deployment **READY** at https://factorypilot-ai-nu.vercel.app (`HTTP 200`, 0 console errors, 0 failed 4xx/5xx requests, screenshot verified `final_step_12.png`); add `SARVAM_API_KEY` + `SECRET_KEY` in Vercel Dashboard to flip `Manual Mode` → `Sarvam Live`
- **Remaining work:** Owner adds `SARVAM_API_KEY` + `SECRET_KEY` in Vercel Dashboard and redeploys, confirms track in dashboard, records 3-min demo video, posts Day 4 update, submits before **2026-12-30 00:00 IST**
- **Social post evidence:** Drafts prepared in `docs/hackathon/DEMO_AND_SOCIAL_PACK.md` (owner approval required)
- **Community contribution evidence:** None submitted

## Day 5 — 2026-12-29
- **Git commit:** `0199502` (`feat: add Production Recovery, Quality Holds, Unified Ops, Knowledge & Operator Warnings`) + Day 5 docs commit
- **Features implemented:** `/api/v1/ops-recovery` & `OpsRecoveryHub.tsx` (**Production Recovery Coordinator** separating repair completion from production resume with blocker gates, **Quality Hold & Release Intelligence** blocking release when required docs are missing, **Unified Factory Operations Intelligence** with planned vs. actual availability, **Factory Knowledge Intelligence** with source-cited investigation summaries, and **Operational Warning Intelligence** voice/text pre-breakdown observations convertible to inspection requests — explicitly non-sensor); configured `SARVAM_API_KEY` on Vercel production and redeployed (`dpl_7jGyjUzhzNf5LSqaUAqaUgJ7jVpT`)
- **Sarvam APIs used in code:** All 7 products live-verified (`saaras:v4`, `sarvam-105b` / `sarvam-105b-conversations`, `bulbul:v4-flash`, `sarvam-vision-v1`, `embeddinggemma-2`, `mayura:v1`, `sarvam-prism`)
- **Tests executed:** `ruff check app ..\scripts` clean; `pytest` **35/35 passed** (fixed `model_copy` dict bug in `update_quality_hold`, re-verified `test_ops_recovery.py` `2 passed in 3.81s`); frontend `typecheck` + `build` passed (`92 modules`, `20.77s`); **Live Vercel production smoke test (`POST /api/v1/ai/smoke-test` → `200`):** `sarvam-105b` PASS (`953.1ms`), `bulbul:v4-flash` PASS (`2132.78ms`, `291708` base64 WAV chars), `3. Unified Ops` `200` with 4 machine cards (`0` console errors, `0` HTTP 4xx/5xx across 28 requests)
- **Demo evidence:** https://factorypilot-ai-nu.vercel.app (`"sarvam_configured": true`, green `Sarvam Live` badge, screenshot `final_step_14.png`)
- **Remaining work:** Owner adds `SECRET_KEY` on Vercel, verifies track (`Open Initiative`) in dashboard, records walkthrough video, submits feedback & final form before **2026-12-30 00:00 IST**
- **Social post evidence:** None submitted (owner approval required)
- **Community contribution evidence:** None submitted
