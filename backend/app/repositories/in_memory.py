"""Thread-safe in-memory store (database-free MVP phase, swap-ready for SQL later)."""

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.security import hash_password
from app.schemas.ai import BreakdownExtractionResult, OperatingStatus, ProposedPriority
from app.schemas.domain import (
    AIProcessingRecord,
    AuditEventPublic,
    ClarificationItem,
    DowntimeMetrics,
    ExtractionStatus,
    InputMode,
    MachinePublic,
    MaintenanceActivityEntry,
    StatusHistoryEntry,
    UserPublic,
    UserRole,
    WorkOrderPublic,
    WorkOrderStatus,
)
from app.schemas.intelligence import ManualDocumentPublic, PrismClassifyResponse
from app.schemas.operations_intel import (
    CostLinePublic,
    CustomerFeedbackPublic,
    InventoryItemPublic,
    ProductionJobPublic,
)
from app.services.cost_saver import AICostSaver
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class UserRecord:
    id: str
    factory_id: str
    email: str
    full_name: str
    password_hash: str
    role: UserRole
    preferred_language: str
    is_active: bool = True

    def to_public(self) -> UserPublic:
        return UserPublic(
            id=self.id,
            factory_id=self.factory_id,
            email=self.email,
            full_name=self.full_name,
            role=self.role,
            preferred_language=self.preferred_language,
        )


@dataclass
class MachineRecord:
    id: str
    factory_id: str
    machine_code: str
    name: str
    category: str
    location_zone: str
    status: str
    keyterms: list[str]
    downtime_cost_per_hour_inr: float | None
    created_at: datetime


@dataclass
class WorkOrderRecord:
    id: str
    factory_id: str
    machine_id: str | None
    reporter_id: str
    idempotency_key: str
    status: WorkOrderStatus
    input_mode: InputMode
    original_report_text: str
    original_language: str
    transcript_raw: str | None
    transcript_corrected: str | None
    reported_symptoms: list[str]
    reported_operating_status: OperatingStatus
    proposed_priority: ProposedPriority
    extraction_status: ExtractionStatus
    ai_extracted: BreakdownExtractionResult | None = None
    prism_classification: PrismClassifyResponse | None = None
    missing_fields: list[str] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)
    clarification_qa: list[ClarificationItem] = field(default_factory=list)
    uncertainty_flags: list[str] = field(default_factory=list)
    human_verified_fields: dict[str, Any] = field(default_factory=dict)
    duplicate_open_work_order_ids: list[str] = field(default_factory=list)
    supervisor_id: str | None = None
    supervisor_decision_notes: str | None = None
    assigned_technician_id: str | None = None
    technician_notes: str | None = None
    work_performed_summary: str | None = None
    verification_notes: str | None = None
    required_part_skus: list[str] = field(default_factory=list)
    parts_used: list[dict[str, Any]] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)
    approved_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    closed_at: datetime | None = None
    updated_at: datetime = field(default_factory=utc_now)
    status_history: list[StatusHistoryEntry] = field(default_factory=list)
    activities: list[MaintenanceActivityEntry] = field(default_factory=list)
    ai_records: list[AIProcessingRecord] = field(default_factory=list)


@dataclass
class ManualDocumentRecord:
    id: str
    factory_id: str
    machine_id: str | None
    filename: str
    mode: str
    job_id: str | None
    status: str
    model: str
    extracted_text: str | None = None
    extracted_data: dict[str, Any] | None = None
    annotations: dict[str, Any] | None = None
    chunks: list[str] = field(default_factory=list)
    error_detail: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


class InMemoryFactoryStore:
    """Single-factory / multi-factory-ready in-memory store with audit log and AI cost saver."""

    def __init__(self, demo_password: str | None = None) -> None:
        self._lock = threading.RLock()
        self.cost_saver = AICostSaver()
        self.users: dict[str, UserRecord] = {}
        self.users_by_email: dict[str, str] = {}
        self.machines: dict[str, MachineRecord] = {}
        self.work_orders: dict[str, WorkOrderRecord] = {}
        self.idempotency_index: dict[tuple[str, str], str] = {}
        self.manuals: dict[str, ManualDocumentRecord] = {}
        self.embeddings: dict[str, list[float]] = {}
        self.cost_lines: dict[str, CostLinePublic] = {}
        self.inventory_items: dict[str, InventoryItemPublic] = {}
        self.production_jobs: dict[str, ProductionJobPublic] = {}
        self.customer_feedback: dict[str, CustomerFeedbackPublic] = {}
        self.recovery_records: dict[str, Any] = {}
        self.quality_holds: dict[str, Any] = {}
        self.observations: dict[str, Any] = {}
        self.audit_events: list[AuditEventPublic] = []
        self._seed(demo_password or get_settings().demo_user_password)

    def _seed(self, demo_password: str) -> None:
        factory_id = "FAC-01"
        pw_hash = hash_password(demo_password)
        seed_users = [
            UserRecord(
                id="usr-operator-1",
                factory_id=factory_id,
                email="operator@demo.factory",
                full_name="Shift A Operator",
                password_hash=pw_hash,
                role=UserRole.OPERATOR,
                preferred_language="hi-IN",
            ),
            UserRecord(
                id="usr-supervisor-1",
                factory_id=factory_id,
                email="supervisor@demo.factory",
                full_name="Line Supervisor",
                password_hash=pw_hash,
                role=UserRole.SUPERVISOR,
                preferred_language="en-IN",
            ),
            UserRecord(
                id="usr-tech-1",
                factory_id=factory_id,
                email="technician@demo.factory",
                full_name="Maintenance Technician",
                password_hash=pw_hash,
                role=UserRole.TECHNICIAN,
                preferred_language="kn-IN",
            ),
            UserRecord(
                id="usr-admin-1",
                factory_id=factory_id,
                email="admin@demo.factory",
                full_name="Factory Admin",
                password_hash=pw_hash,
                role=UserRole.FACTORY_ADMIN,
                preferred_language="en-IN",
            ),
        ]
        for user in seed_users:
            self.users[user.id] = user
            self.users_by_email[user.email.lower()] = user.id

        now = utc_now()
        seed_machines = [
            MachineRecord(
                id="mch-cnc-04",
                factory_id=factory_id,
                machine_code="CNC-04",
                name="CNC Turning Center 04",
                category="CNC Lathe",
                location_zone="Bay A",
                status="OPERATIONAL",
                keyterms=["CNC-04", "spindle", "chuck", "coolant", "turret", "Fanuc"],
                downtime_cost_per_hour_inr=None,
                created_at=now,
            ),
            MachineRecord(
                id="mch-vmc-02",
                factory_id=factory_id,
                machine_code="VMC-02",
                name="Vertical Machining Center 02",
                category="VMC",
                location_zone="Bay A",
                status="OPERATIONAL",
                keyterms=["VMC-02", "ATC", "spindle", "servo", "PLC", "alarm"],
                downtime_cost_per_hour_inr=None,
                created_at=now,
            ),
            MachineRecord(
                id="mch-lathe-01",
                factory_id=factory_id,
                machine_code="LATHE-01",
                name="Conventional Lathe 01",
                category="Lathe",
                location_zone="Bay B",
                status="OPERATIONAL",
                keyterms=["LATHE-01", "gearbox", "bearing", "belt", "motor"],
                downtime_cost_per_hour_inr=None,
                created_at=now,
            ),
            MachineRecord(
                id="mch-press-01",
                factory_id=factory_id,
                machine_code="HYD-PRESS-01",
                name="Hydraulic Press 01",
                category="Press",
                location_zone="Bay C",
                status="OPERATIONAL",
                keyterms=["HYD-PRESS-01", "hydraulic", "oil leak", "valve", "pressure"],
                downtime_cost_per_hour_inr=None,
                created_at=now,
            ),
        ]
        for machine in seed_machines:
            self.machines[machine.id] = machine

    def add_audit_event(
        self,
        *,
        factory_id: str,
        actor: UserRecord,
        event_type: str,
        entity_type: str,
        entity_id: str,
        payload: dict[str, Any] | None = None,
    ) -> AuditEventPublic:
        event = AuditEventPublic(
            id=f"aud-{uuid.uuid4().hex[:12]}",
            factory_id=factory_id,
            actor_id=actor.id,
            actor_role=actor.role,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload or {},
            timestamp=utc_now(),
        )
        with self._lock:
            self.audit_events.append(event)
        return event

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._lock:
            uid = self.users_by_email.get(email.strip().lower())
            return self.users.get(uid) if uid else None

    def get_user(self, user_id: str) -> UserRecord | None:
        with self._lock:
            return self.users.get(user_id)

    def list_technicians(self, factory_id: str) -> list[UserPublic]:
        with self._lock:
            return [
                u.to_public()
                for u in self.users.values()
                if u.factory_id == factory_id and u.role == UserRole.TECHNICIAN and u.is_active
            ]

    def get_machine(self, factory_id: str, machine_id: str) -> MachineRecord | None:
        with self._lock:
            m = self.machines.get(machine_id)
            if m and m.factory_id == factory_id:
                return m
            return None

    def find_machine_by_code(self, factory_id: str, code: str | None) -> MachineRecord | None:
        if not code:
            return None
        normalized = code.strip().upper()
        with self._lock:
            for m in self.machines.values():
                if m.factory_id == factory_id and m.machine_code.upper() == normalized:
                    return m
            return None

    def list_machine_codes(self, factory_id: str) -> list[str]:
        with self._lock:
            return [m.machine_code for m in self.machines.values() if m.factory_id == factory_id]

    def collect_keyterms(self, factory_id: str, machine_id: str | None = None) -> list[str]:
        with self._lock:
            terms: list[str] = []
            seen: set[str] = set()
            machines = (
                [self.machines[machine_id]]
                if machine_id and machine_id in self.machines
                else [m for m in self.machines.values() if m.factory_id == factory_id]
            )
            for m in machines:
                if m.factory_id != factory_id:
                    continue
                for term in [m.machine_code, *m.keyterms]:
                    key = term.lower()
                    if key not in seen:
                        seen.add(key)
                        terms.append(term)
            return terms[:50]

    def to_machine_public(self, m: MachineRecord) -> MachinePublic:
        open_count = sum(
            1
            for wo in self.work_orders.values()
            if wo.factory_id == m.factory_id
            and wo.machine_id == m.id
            and wo.status in OPEN_WORK_ORDER_STATUSES
        )
        total_count = sum(
            1
            for wo in self.work_orders.values()
            if wo.factory_id == m.factory_id and wo.machine_id == m.id
        )
        return MachinePublic(
            id=m.id,
            factory_id=m.factory_id,
            machine_code=m.machine_code,
            name=m.name,
            category=m.category,
            location_zone=m.location_zone,
            status=m.status,
            keyterms=list(m.keyterms),
            downtime_cost_per_hour_inr=m.downtime_cost_per_hour_inr,
            open_work_order_count=open_count,
            total_work_order_count=total_count,
            created_at=m.created_at,
        )

    def find_open_work_orders_for_machine(
        self, factory_id: str, machine_id: str | None, *, exclude_id: str | None = None
    ) -> list[str]:
        if not machine_id:
            return []
        with self._lock:
            return [
                wo.id
                for wo in self.work_orders.values()
                if wo.factory_id == factory_id
                and wo.machine_id == machine_id
                and wo.status in OPEN_WORK_ORDER_STATUSES
                and wo.id != exclude_id
            ]

    def count_machine_history(
        self, factory_id: str, machine_id: str | None, *, exclude_id: str | None = None
    ) -> int:
        if not machine_id:
            return 0
        with self._lock:
            return sum(
                1
                for wo in self.work_orders.values()
                if (
                    wo.factory_id == factory_id
                    and wo.machine_id == machine_id
                    and wo.id != exclude_id
                )
            )

    def compute_downtime(self, wo: WorkOrderRecord) -> DowntimeMetrics:
        machine = self.machines.get(wo.machine_id) if wo.machine_id else None
        rate = machine.downtime_cost_per_hour_inr if machine else None

        response_min = (
            round((wo.started_at - wo.created_at).total_seconds() / 60, 2)
            if wo.started_at
            else None
        )
        repair_min = (
            round((wo.completed_at - wo.started_at).total_seconds() / 60, 2)
            if wo.started_at and wo.completed_at
            else None
        )
        end_ref = wo.closed_at or wo.completed_at
        total_min = (
            round((end_ref - wo.created_at).total_seconds() / 60, 2) if end_ref else None
        )
        est_cost = (
            round((total_min / 60.0) * rate, 2)
            if total_min is not None and rate is not None
            else None
        )
        if rate is None:
            note = "Configure machine hourly downtime rate to calculate estimated INR cost."
        elif total_min is None:
            note = "Work order still open; final cost calculated on completion/closure."
        else:
            note = "Estimated from measured duration x owner-configured hourly rate."

        return DowntimeMetrics(
            response_minutes=response_min,
            repair_minutes=repair_min,
            total_downtime_minutes=total_min,
            configured_hourly_rate_inr=rate,
            estimated_downtime_cost_inr=est_cost,
            estimation_note=note,
        )

    def to_work_order_public(self, wo: WorkOrderRecord) -> WorkOrderPublic:
        with self._lock:
            machine = self.machines.get(wo.machine_id) if wo.machine_id else None
            reporter = self.users.get(wo.reporter_id)
            tech = self.users.get(wo.assigned_technician_id) if wo.assigned_technician_id else None
            return WorkOrderPublic(
                id=wo.id,
                factory_id=wo.factory_id,
                machine_id=wo.machine_id,
                machine_code=machine.machine_code if machine else None,
                reporter_id=wo.reporter_id,
                reporter_name=reporter.full_name if reporter else wo.reporter_id,
                idempotency_key=wo.idempotency_key,
                status=wo.status,
                input_mode=wo.input_mode,
                original_report_text=wo.original_report_text,
                original_language=wo.original_language,
                transcript_raw=wo.transcript_raw,
                transcript_corrected=wo.transcript_corrected,
                reported_symptoms=list(wo.reported_symptoms),
                reported_operating_status=wo.reported_operating_status,
                proposed_priority=wo.proposed_priority,
                extraction_status=wo.extraction_status,
                ai_extracted=wo.ai_extracted,
                prism_classification=wo.prism_classification,
                missing_fields=list(wo.missing_fields),
                clarification_questions=list(wo.clarification_questions),
                clarification_qa=list(wo.clarification_qa),
                uncertainty_flags=list(wo.uncertainty_flags),
                human_verified_fields=dict(wo.human_verified_fields),
                duplicate_open_work_order_ids=list(wo.duplicate_open_work_order_ids),
                recent_machine_history_count=self.count_machine_history(
                    wo.factory_id, wo.machine_id, exclude_id=wo.id
                ),
                supervisor_id=wo.supervisor_id,
                supervisor_decision_notes=wo.supervisor_decision_notes,
                assigned_technician_id=wo.assigned_technician_id,
                assigned_technician_name=tech.full_name if tech else None,
                technician_notes=wo.technician_notes,
                work_performed_summary=wo.work_performed_summary,
                verification_notes=wo.verification_notes,
                required_part_skus=list(wo.required_part_skus),
                parts_used=list(wo.parts_used),
                created_at=wo.created_at,
                approved_at=wo.approved_at,
                started_at=wo.started_at,
                completed_at=wo.completed_at,
                closed_at=wo.closed_at,
                updated_at=wo.updated_at,
                downtime=self.compute_downtime(wo),
                status_history=list(wo.status_history),
                activities=list(wo.activities),
                ai_records=list(wo.ai_records),
            )

    def to_manual_public(self, doc: ManualDocumentRecord) -> ManualDocumentPublic:
        machine = self.machines.get(doc.machine_id) if doc.machine_id else None
        return ManualDocumentPublic(
            id=doc.id,
            factory_id=doc.factory_id,
            machine_id=doc.machine_id,
            machine_code=machine.machine_code if machine else None,
            filename=doc.filename,
            mode=doc.mode,  # type: ignore[arg-type]
            job_id=doc.job_id,
            status=doc.status,
            model=doc.model,
            extracted_text=doc.extracted_text,
            extracted_data=doc.extracted_data,
            annotations=doc.annotations,
            chunk_count=len(doc.chunks),
            error_detail=doc.error_detail,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )


_STORE = InMemoryFactoryStore()


def get_store() -> InMemoryFactoryStore:
    return _STORE
