"""Schemas for Recovery Coordinator, Quality Holds, Unified Ops, Knowledge & Warnings."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# ---- 1. Production Recovery Coordinator (Priority 1) ----

BlockerCategory = Literal["MATERIAL", "TOOLING", "INSPECTION", "OPERATOR", "APPROVAL", "OTHER"]


class RecoveryBlockerCreate(BaseModel):
    category: BlockerCategory
    description: str = Field(..., min_length=2, max_length=400)
    owner_name: str = Field(..., min_length=1, max_length=100)
    owner_role: str = Field(default="SUPERVISOR", max_length=40)


class RecoveryBlockerUpdate(BaseModel):
    status: Literal["OPEN", "RESOLVED"]
    resolution_note: str = Field(default="", max_length=500)


class RecoveryBlocker(BaseModel):
    id: str
    category: BlockerCategory
    description: str
    owner_name: str
    owner_role: str
    status: Literal["OPEN", "RESOLVED"] = "OPEN"
    resolution_note: str = ""
    created_at: datetime
    resolved_at: datetime | None = None


class ProductionRecoveryCreate(BaseModel):
    work_order_id: str = Field(..., min_length=2, max_length=64)
    affected_job_codes: list[str] = Field(default_factory=list, max_length=20)
    initial_blockers: list[RecoveryBlockerCreate] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=600)


class ProductionRecoveryResumeRequest(BaseModel):
    notes: str = Field(default="", max_length=600)
    force_resume_with_open_blockers: bool = False


class ProductionRecoveryRecord(BaseModel):
    id: str
    factory_id: str
    work_order_id: str
    machine_id: str | None = None
    machine_code: str | None = None
    affected_job_codes: list[str] = Field(default_factory=list)
    status: Literal["AWAITING_REPAIR", "BLOCKED_AFTER_REPAIR", "PRODUCTION_RESUMED"]
    breakdown_reported_at: datetime
    repair_completed_at: datetime | None = None
    production_resumed_at: datetime | None = None
    repair_duration_minutes: float | None = None
    post_repair_recovery_delay_minutes: float | None = None
    total_breakdown_to_recovery_minutes: float | None = None
    open_blocker_count: int = 0
    blockers: list[RecoveryBlocker] = Field(default_factory=list)
    notes: str = ""
    created_at: datetime
    updated_at: datetime


# ---- 2. Quality Hold & Release Intelligence ----


class QualityDocItem(BaseModel):
    doc_name: str = Field(..., min_length=2, max_length=120)
    completed: bool = False
    reference_note: str = Field(default="", max_length=300)


class QualityMeasurement(BaseModel):
    parameter: str = Field(..., min_length=1, max_length=100)
    spec_value: str = Field(..., min_length=1, max_length=80)
    measured_value: str = Field(..., min_length=1, max_length=80)
    within_tolerance: bool = True


class QualityHoldCreate(BaseModel):
    job_code: str = Field(..., min_length=2, max_length=60)
    product_name: str = Field(..., min_length=2, max_length=120)
    hold_reason: str = Field(..., min_length=2, max_length=500)
    inspected_qty: int = Field(default=0, ge=0, le=10_000_000)
    accepted_qty: int = Field(default=0, ge=0, le=10_000_000)
    rework_qty: int = Field(default=0, ge=0, le=10_000_000)
    rejected_qty: int = Field(default=0, ge=0, le=10_000_000)
    required_docs: list[str] = Field(
        default_factory=lambda: [
            "Dimension Inspection Report",
            "Visual Check Sign-Off",
            "Quality Supervisor Approval",
        ],
        max_length=15,
    )
    measurements: list[QualityMeasurement] = Field(default_factory=list, max_length=30)


class QualityHoldUpdate(BaseModel):
    inspected_qty: int | None = Field(default=None, ge=0, le=10_000_000)
    accepted_qty: int | None = Field(default=None, ge=0, le=10_000_000)
    rework_qty: int | None = Field(default=None, ge=0, le=10_000_000)
    rejected_qty: int | None = Field(default=None, ge=0, le=10_000_000)
    docs: list[QualityDocItem] | None = None
    measurements: list[QualityMeasurement] | None = None
    inspection_notes: str | None = Field(default=None, max_length=1000)


class QualityReleaseRequest(BaseModel):
    release_notes: str = Field(..., min_length=2, max_length=600)


class QualityHoldRecord(BaseModel):
    id: str
    factory_id: str
    job_code: str
    product_name: str
    hold_reason: str
    status: Literal["HOLD", "READY_FOR_RELEASE", "RELEASED"] = "HOLD"
    inspected_qty: int = 0
    accepted_qty: int = 0
    rework_qty: int = 0
    rejected_qty: int = 0
    docs: list[QualityDocItem] = Field(default_factory=list)
    missing_docs: list[str] = Field(default_factory=list)
    measurements: list[QualityMeasurement] = Field(default_factory=list)
    inspection_notes: str = ""
    held_by: str
    released_by: str | None = None
    release_notes: str | None = None
    created_at: datetime
    released_at: datetime | None = None
    updated_at: datetime


# ---- 3. Unified Factory Operations Intelligence ----


class MachineOpsStatus(BaseModel):
    machine_id: str
    machine_code: str
    name: str
    operational_status: str
    availability_status: Literal["RUNNING", "DOWN_MAINTENANCE", "BLOCKED_RECOVERY"]
    open_work_orders: int
    active_recovery_blockers: int
    active_quality_holds: int
    planned_minutes: float
    measured_downtime_minutes: float
    actual_available_minutes: float
    availability_percent: float | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class UnifiedOpsReport(BaseModel):
    factory_id: str
    planned_minutes_per_machine: float
    machines: list[MachineOpsStatus]
    recurring_stoppage_categories: list[dict[str, Any]]
    total_open_blockers: int
    total_quality_holds_active: int
    total_operator_warnings: int
    avg_post_repair_delay_minutes: float | None = None
    evidence_summary: list[str]
    note: str


# ---- 4. Factory Knowledge Intelligence ----


class KnowledgeInvestigateRequest(BaseModel):
    symptom_query: str = Field(..., min_length=2, max_length=500)
    machine_id: str | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    language_code: Literal["en-IN", "hi-IN", "kn-IN"] = "en-IN"


class KnowledgeInvestigateResponse(BaseModel):
    symptom_query: str
    machine_code: str | None = None
    repeated_failure_count: int
    previous_corrective_actions: list[str]
    manual_references: list[str]
    evidence_ids: list[str]
    hits: list[dict[str, Any]]
    investigation_summary: str
    llm_model: str
    fallback_used: bool = False
    note: str


# ---- 5. Operational Warning Intelligence (Pre-Breakdown Voice/Text Observations) ----

ObservationType = Literal[
    "SOUND", "VIBRATION", "TEMPERATURE", "PERFORMANCE", "LEAK", "OTHER"
]


class OperatorObservationCreate(BaseModel):
    machine_id: str = Field(..., min_length=2, max_length=64)
    observation_type: ObservationType
    symptom_text: str = Field(..., min_length=3, max_length=1000)
    input_mode: Literal["TEXT", "VOICE"] = "TEXT"
    language_code: str = Field(default="en-IN", max_length=16)
    perceived_severity: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"


class OperatorObservationRecord(BaseModel):
    id: str
    factory_id: str
    machine_id: str
    machine_code: str
    reporter_id: str
    reporter_name: str
    observation_type: ObservationType
    symptom_text: str
    input_mode: Literal["TEXT", "VOICE"]
    language_code: str
    perceived_severity: Literal["LOW", "MEDIUM", "HIGH"]
    pattern_count_on_machine: int = 1
    pattern_alert: bool = False
    related_historical_wo_ids: list[str] = Field(default_factory=list)
    linked_work_order_id: str | None = None
    observed_at: datetime


class OperationalWarningsResponse(BaseModel):
    factory_id: str
    total_observations: int
    pattern_alerts: list[str]
    observations: list[OperatorObservationRecord]
    methodology_note: str = (
        "Human-reported operator observations and historical pattern comparison. "
        "This is NOT predictive maintenance based on sensors; sensor-based prediction "
        "would require additional machine data and validation."
    )
