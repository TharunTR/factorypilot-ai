# Database Design — FactoryPilot AI (Milestone 2 Plan)

**Dev Engine:** SQLite | **Prod/Docker Engine:** PostgreSQL 16 | **Migrations:** Alembic

## Planned Entities
- `factories`
- `users` (with role enum: `OPERATOR`, `SUPERVISOR`, `TECHNICIAN`, `FACTORY_ADMIN`)
- `machines` (including `keyterms_json` for Saaras v4 recognition biasing)
- `work_orders` (preserving `original_report_text` and `transcript_raw` separately from `transcript_corrected`, `ai_extracted_json`, and `human_verified_fields_json`; `idempotency_key` unique per factory)
- `work_order_status_history`
- `technician_assignments`
- `maintenance_activities`
- `attachments` (audio metadata + retention TTL)
- `ai_processing_records` (provider, model_id, request_id, latency_ms, status, error_code)
- `audit_events` (append-only)

## Work-Order State Machine
`DRAFT`, `SUBMITTED`, `NEEDS_CLARIFICATION`, `PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `ASSIGNED`, `IN_PROGRESS`, `PENDING_VERIFICATION`, `CLOSED`, `CANCELLED`.
