# Security & Industrial Safety Baseline

## Implemented in M1
- Secrets managed via environment variables (`.env` gitignored; `.env.example` committed with placeholders only)
- Non-root container user (`appuser`) in backend Dockerfile
- Request correlation (`X-Request-ID`) and structured JSON logging without leaking credentials
- Explicit CORS origin allowlist

## Planned in M2–M6
- Password hashing (`argon2` / `bcrypt`) and signed expiring JWT auth
- Backend-enforced RBAC and strict `factory_id` tenant isolation
- Route rate limiting and strict audio upload validation (extension, MIME, size, <=30s duration, TTL)
- API timeouts and bounded retries (never retry `400/402/403/413/422`)
- Append-only audit events

## Mandatory Safety Rules
- Never send control commands to CNC or industrial machinery
- Never declare machinery safe via AI
- Never auto-authorize hazardous work
- Always preserve manual reporting fallback if Sarvam APIs fail
