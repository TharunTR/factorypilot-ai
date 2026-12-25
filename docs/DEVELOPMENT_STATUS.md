# Development Status — FactoryPilot AI

**Last Updated:** 2026-12-25 (IST)  
**Current Phase:** Database-Free MVP — Requirements & Core Workflows  
**Target Repository:** `https://github.com/TharunTR/factorypilot-ai.git`  
**Hackathon Window:** Dec 25 – Dec 30, 2026 (cutoff: 12:00 AM IST Dec 30)

## Scope Adjustment (2026-12-25)
Per project owner decision: **no database in the initial phase**. Persistence uses a clean in-memory repository layer so core requirements, breakdown-to-resolution workflows, and Sarvam AI integrations come first. SQLite / PostgreSQL + Alembic migrations are deferred until after requirements validation.

## Milestone Tracker

| Milestone | Status | Notes |
| :--- | :--- | :--- |
| M0 — Requirements & Research | Completed | Verified Sarvam docs, hackathon rules, competitor scan, architecture |
| M1 — Foundation (DB-free) | Completed | FastAPI + React/TS/Vite/Tailwind + Docker Compose (`backend`, `frontend`) + full PRD |
| M2 — Core Backend (In-Memory) | Completed | Seeded auth/RBAC (4 roles), machines with `keyterms` & hourly downtime rates, state machine, immutable audit log, AI cache & usage telemetry |
| M3 — Manual Workflow | Completed | Full Breakdown-to-Resolution with manual fallback when AI fails (`16/16 pytest` clean) |
| M4 — Sarvam Integration | Live Verified (all 3 APIs + E2E) | Saaras v4, Sarvam 105B, Bulbul v4-flash + exact-hash cache verified live (`test_live_workflow.py` passed) |
| M5 — Complete Frontend | Complete (UI Verified Live) | Role Entry + `EN`/`HI`/`KN` switcher, voice-first `OperatorView`, `SupervisorView`, `TechnicianView`, `AdminView`, **Tier-1 upgrades** (trilingual printable QR stickers + `?machine=` deep-link, 6:00 PM spoken Shift Briefing via `sarvam-105b-conversations` + `bulbul:v4-flash`, formula-safe CSV export) |
| M6 — Reliability & Evaluation | Not Started | Security, RBAC, prompt-injection, multilingual AI evaluation |
| M7 — Deployment & Submission | Not Started | Live demo, Docker verification, README, video, submission |
| M8 — Persistence & Commercial Pilot | Deferred | Add SQLite/PostgreSQL + Alembic + real workshop pilot |
