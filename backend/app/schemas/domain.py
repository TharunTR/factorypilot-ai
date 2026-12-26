"""Typed domain schemas for auth, factories, machines, work orders, cost tracking, and audit."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.ai import BreakdownExtractionResult, OperatingStatus, ProposedPriority
from app.schemas.intelligence import PrismClassifyResponse


class UserRole(StrEnum):
    OPERATOR = "OPERATOR"
    SUPERVISOR = "SUPERVISOR"
    TECHNICIAN = "TECHNICIAN"
    FACTORY_ADMIN = "FACTORY_ADMIN"


class WorkOrderStatus(StrEnum):
    DRAFT = "DRAFT"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    SUBMITTED = "SUBMITTED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class ExtractionStatus(StrEnum):
    NOT_RUN = "NOT_RUN"
    COMPLETED = "COMPLETED"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    FAILED_MANUAL_FALLBACK = "FAILED_MANUAL_FALLBACK"


class InputMode(StrEnum):
    TEXT = "TEXT"
    VOICE = "VOICE"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)


class UserPublic(BaseModel):
    id: str
    factory_id: str
    email: str
    full_name: str
    role: UserRole
    preferred_language: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserPublic


class MachineCreate(BaseModel):
    machine_code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(..., min_length=2, max_length=64)
    location_zone: str = Field(..., min_length=1, max_length=64)
    status: str = Field(default="OPERATIONAL", max_length=32)
    keyterms: list[str] = Field(default_factory=list, max_length=50)
    downtime_cost_per_hour_inr: float | None = Field(default=None, ge=0, le=1_000_000)


class MachineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    location_zone: str | None = Field(default=None, min_length=1, max_length=64)
    status: str | None = Field(default=None, max_length=32)
    keyterms: list[str] | None = Field(default=None, max_length=50)
    downtime_cost_per_hour_inr: float | None = Field(default=None, ge=0, le=1_000_000)


class MachinePublic(BaseModel):
    id: str
    factory_id: str
    machine_code: str
    name: str
    category: str
    location_zone: str
    status: str
    keyterms: list[str]
    downtime_cost_per_hour_inr: float | None = None
    open_work_order_count: int = 0
    total_work_order_count: int = 0
    created_at: datetime


class PartUsageItem(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)
    qty: float = Field(..., gt=0, le=100_000)


class WorkOrderCreateRequest(BaseModel):
    idempotency_key: str = Field(..., min_length=4, max_length=128)
    machine_id: str | None = None
    original_report_text: str = Field(..., min_length=3, max_length=4000)
    original_language: str = Field(default="en-IN", max_length=16)
    input_mode: InputMode = InputMode.TEXT
    transcript_raw: str | None = None
    reported_symptoms: list[str] = Field(default_factory=list)
    reported_operating_status: OperatingStatus = OperatingStatus.UNKNOWN
    proposed_priority: ProposedPriority = ProposedPriority.MEDIUM
    required_part_skus: list[str] = Field(default_factory=list, max_length=20)
    run_ai_extraction: bool = True


class TranscriptCorrectionRequest(BaseModel):
    transcript_corrected: str = Field(..., min_length=2, max_length=4000)
    reason: str | None = Field(default=None, max_length=300)


class ClarificationItem(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)
    answer: str = Field(..., min_length=1, max_length=1000)


class ClarificationRequest(BaseModel):
    answers: list[ClarificationItem] = Field(..., min_length=1)
    machine_id: str | None = None
    reported_symptoms: list[str] | None = None
    reported_operating_status: OperatingStatus | None = None


class SubmitWorkOrderRequest(BaseModel):
    machine_id: str | None = None
    reported_symptoms: list[str] | None = None
    reported_operating_status: OperatingStatus | None = None
    proposed_priority: ProposedPriority | None = None
    required_part_skus: list[str] | None = None
    confirm_original_reviewed: bool = True


class SupervisorReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(APPROVE|REJECT|REQUEST_CLARIFICATION)$")
    reason: str = Field(default="", max_length=1000)
    machine_id: str | None = None
    reported_symptoms: list[str] | None = None
    reported_operating_status: OperatingStatus | None = None
    proposed_priority: ProposedPriority | None = None
    required_part_skus: list[str] | None = None
    clarification_questions: list[str] = Field(default_factory=list)


class AssignTechnicianRequest(BaseModel):
    technician_id: str = Field(..., min_length=1)
    reason: str = Field(default="Assigned by supervisor", max_length=300)


class ProgressUpdateRequest(BaseModel):
    note: str = Field(..., min_length=2, max_length=2000)


class CompleteWorkOrderRequest(BaseModel):
    work_performed_summary: str = Field(..., min_length=3, max_length=3000)
    technician_notes: str = Field(default="", max_length=2000)
    parts_used: list[PartUsageItem] = Field(default_factory=list, max_length=20)


class VerifyWorkOrderRequest(BaseModel):
    decision: str = Field(..., pattern="^(CLOSE|SEND_BACK)$")
    verification_notes: str = Field(..., min_length=2, max_length=2000)


class CancelWorkOrderRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)


class StatusHistoryEntry(BaseModel):
    previous_status: WorkOrderStatus | None
    new_status: WorkOrderStatus
    actor_id: str
    actor_name: str
    actor_role: UserRole
    reason: str
    timestamp: datetime


class MaintenanceActivityEntry(BaseModel):
    id: str
    actor_id: str
    actor_name: str
    actor_role: UserRole
    activity_type: str
    notes: str
    timestamp: datetime


class AIProcessingRecord(BaseModel):
    id: str
    product: str
    model_id: str
    request_id: str | None
    status: str
    latency_ms: float
    cache_hit: bool
    error_code: str | None = None
    timestamp: datetime


class DowntimeMetrics(BaseModel):
    response_minutes: float | None = None
    repair_minutes: float | None = None
    total_downtime_minutes: float | None = None
    configured_hourly_rate_inr: float | None = None
    estimated_downtime_cost_inr: float | None = None
    estimation_note: str


class WorkOrderPublic(BaseModel):
    id: str
    factory_id: str
    machine_id: str | None
    machine_code: str | None
    reporter_id: str
    reporter_name: str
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
    missing_fields: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    clarification_qa: list[ClarificationItem] = Field(default_factory=list)
    uncertainty_flags: list[str] = Field(default_factory=list)
    human_verified_fields: dict[str, Any] = Field(default_factory=dict)
    duplicate_open_work_order_ids: list[str] = Field(default_factory=list)
    recent_machine_history_count: int = 0
    supervisor_id: str | None = None
    supervisor_decision_notes: str | None = None
    assigned_technician_id: str | None = None
    assigned_technician_name: str | None = None
    technician_notes: str | None = None
    work_performed_summary: str | None = None
    verification_notes: str | None = None
    required_part_skus: list[str] = Field(default_factory=list)
    parts_used: list[PartUsageItem] = Field(default_factory=list)
    created_at: datetime
    approved_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    closed_at: datetime | None = None
    updated_at: datetime
    downtime: DowntimeMetrics
    status_history: list[StatusHistoryEntry] = Field(default_factory=list)
    activities: list[MaintenanceActivityEntry] = Field(default_factory=list)
    ai_records: list[AIProcessingRecord] = Field(default_factory=list)


class WorkOrderCreateResponse(BaseModel):
    work_order: WorkOrderPublic
    duplicate_submission_prevented: bool
    open_issue_warning: str | None = None


class AuditEventPublic(BaseModel):
    id: str
    factory_id: str
    actor_id: str
    actor_role: UserRole
    event_type: str
    entity_type: str
    entity_id: str
    payload: dict[str, Any]
    timestamp: datetime


class AIUsageSummary(BaseModel):
    live_calls: dict[str, int]
    cache_hits: dict[str, int]
    failed_calls: dict[str, int]
    total_live_calls: int
    total_cache_hits: int
    cache_hit_rate_percent: float
    tts_characters_saved_by_cache: int
    llm_input_chars_saved_by_cache: int
    stt_bytes_saved_by_cache: int
    duplicate_submissions_prevented: int
    cache_entries: int


class OperationalSummary(BaseModel):
    total_work_orders: int
    by_status: dict[str, int]
    duplicate_submissions_prevented: int
    repeat_issue_machines: list[dict[str, Any]]
    total_measured_downtime_minutes: float
    estimated_downtime_cost_inr: float | None
    machines_with_cost_rate: int
    total_machines: int
    ai_usage: AIUsageSummary
    note: str


class ShiftBriefingRequest(BaseModel):
    language_code: str = Field(default="en-IN", pattern="^(en-IN|hi-IN|kn-IN)$")
    include_audio: bool = True


class ShiftBriefingResponse(BaseModel):
    summary_text: str
    language_code: str
    snapshot: dict[str, Any]
    llm_model: str
    llm_fallback_used: bool = False
    llm_cache_hit: bool = False
    llm_latency_ms: float = 0.0
    audio_base64: str | None = None
    audio_codec: str = "wav"
    tts_fallback_used: bool = False
    tts_cache_hit: bool = False
    tts_latency_ms: float = 0.0
