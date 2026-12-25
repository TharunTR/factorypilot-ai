# Agent Architecture — Controlled AI Workflow (Milestone 4)

## Design Principles
- **Human-in-the-loop:** Operator confirms report; supervisor approves work order and verifies closure.
- **No direct DB access:** LLM outputs structured JSON or allowlisted tool proposals validated strictly by backend code.
- **No self-approval:** AI can never transition a work order to `APPROVED`, `CLOSED`, or `CANCELLED`.
- **Safety boundary:** AI never sends machine commands, declares machinery safe, or states unverified repair procedures as fact.

## Permitted Tool Allowlist (Planned for M4)
- `get_machine_details`
- `check_open_work_orders`
- `create_work_order_draft`
- `request_supervisor_approval`
- `assign_technician`
- `update_work_progress`
- `submit_completion`
- `retrieve_maintenance_history`

Every tool validates user identity, RBAC role, factory ownership (`factory_id`), Pydantic schema, workflow state transition, and writes an immutable audit event.
