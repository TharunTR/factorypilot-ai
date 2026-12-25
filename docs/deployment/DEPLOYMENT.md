# Deployment Guide — FactoryPilot AI

## Local Docker Compose
```bash
cp .env.example .env
# Populate local secrets in .env
docker compose up --build
```
Services:
- `db` — PostgreSQL 16 (`postgres_data` persistent volume, `pg_isready` healthcheck)
- `backend` — FastAPI on port `8000` (`audio_data` volume, `/ready` healthcheck)
- `frontend` — Nginx serving React build on port `3000` (`/healthz` healthcheck)

## Low-Cost Production Hosting Options (Post-M6)
- **Option A (fastest demo):** Container host (Render/Railway/Fly.io) + managed Postgres + Cloudflare Pages/Vercel for static frontend.
- **Option B (predictable SME cost):** Single VPS running Docker Compose + Caddy automatic TLS + automated nightly `pg_dump` backups.

*No paid cloud account is assumed. Backup/restore and monitoring commands will be expanded in Milestone 7.*
