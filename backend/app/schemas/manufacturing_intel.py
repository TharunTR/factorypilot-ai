"""Typed schemas for the 5 Manufacturing Intelligence capabilities."""

from typing import Any, Literal

from pydantic import BaseModel, Field

# ---- 1. Connected 6-Department Impact Report ----


class DepartmentImpactView(BaseModel):
    department: Literal[
        "maintenance",
        "inventory",
        "procurement",
        "production",
        "finance",
        "customer_operations",
    ]
    label: str
    status: Literal["CRITICAL", "AT_RISK", "ATTENTION", "NORMAL"]
    headline: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    items: list[str] = Field(default_factory=list)


class ConnectedImpactReport(BaseModel):
    factory_id: str
    overall_risk_level: str
    machine_filter: str | None = None
    departments: list[DepartmentImpactView]
    chain_count: int
    recommended_actions: list[str] = Field(default_factory=list)
    note: str


# ---- 2. Early Warning Intelligence ----


class WarningSignal(BaseModel):
    id: str
    machine_id: str
    machine_code: str
    signal_type: Literal[
        "RECURRING_BREAKDOWNS",
        "SHORTENING_INTERVAL",
        "REPEATED_PART_CONSUMPTION",
        "RECURRING_CATEGORY",
    ]
    severity: Literal["HIGH", "MEDIUM", "LOW"]
    title: str
    evidence: list[str]
    recommendation: str


class EarlyWarningReport(BaseModel):
    factory_id: str
    total_signals: int
    machines_flagged: list[str]
    signals: list[WarningSignal]
    methodology_note: str = (
        "Historical-pattern risk detection computed from recorded maintenance reports, "
        "timestamps, and spare-part usage. Without live sensor data, this is NOT "
        "real-time physical failure prediction."
    )


# ---- 3. Factory Memory Engine ----


class FactoryMemoryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)
    machine_id: str | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    include_work_orders: bool = True
    include_manuals: bool = True
    include_spare_parts: bool = True


class FactoryMemoryHit(BaseModel):
    source_type: Literal["work_order", "repair_note", "manual", "spare_part"]
    source_id: str
    title: str
    machine_code: str | None = None
    snippet: str
    resolution_summary: str | None = None
    parts_used: list[str] = Field(default_factory=list)
    score: float


class FactoryMemoryResponse(BaseModel):
    question: str
    model: str
    indexed_records: int
    hits: list[FactoryMemoryHit]
    synthesized_answer: str
    fallback_used: bool = False
    latency_ms: float = 0.0
    note: str


# ---- 4. Cost Consequence Simulator ----


class SimulatorRequest(BaseModel):
    machine_id: str | None = None
    work_order_id: str | None = None
    sku: str | None = None
    order_qty: float | None = Field(default=None, gt=0, le=100_000)
    operating_hours_per_day: float = Field(default=8.0, gt=0, le=24)
    # Option A override (defaults to inventory lead_time_days and unit_cost_inr)
    baseline_lead_time_days: float | None = Field(default=None, ge=0, le=365)
    baseline_unit_cost_inr: float | None = Field(default=None, ge=0, le=10_000_000)
    # Option B: Alternative supplier
    alt_supplier_name: str | None = Field(default=None, max_length=120)
    alt_unit_cost_inr: float | None = Field(default=None, ge=0, le=10_000_000)
    alt_lead_time_days: float | None = Field(default=None, ge=0, le=365)
    alt_shipping_cost_inr: float = Field(default=0.0, ge=0, le=10_000_000)
    # Option C: Reroute to alternate machine
    alternate_machine_id: str | None = None
    changeover_hours: float = Field(default=4.0, ge=0, le=168)
    rescheduling_cost_inr: float = Field(default=0.0, ge=0, le=10_000_000)
    # Optional hourly rate override if machine rate is not configured
    hourly_downtime_rate_override_inr: float | None = Field(default=None, ge=0, le=1_000_000)


class ScenarioOption(BaseModel):
    option_id: Literal["wait_existing_supplier", "alternative_supplier", "reroute_machine"]
    title: str
    expected_downtime_hours: float | None = None
    estimated_downtime_cost_inr: float | None = None
    estimated_purchase_cost_inr: float = 0.0
    estimated_additional_cost_inr: float = 0.0
    estimated_total_cost_inr: float | None = None
    schedule_impact: str
    assumptions: list[str] = Field(default_factory=list)
    available: bool = True


class SimulatorResponse(BaseModel):
    machine_code: str | None = None
    sku: str | None = None
    hourly_rate_inr: float | None = None
    hourly_rate_source: str
    scenarios: list[ScenarioOption]
    recommended_option_id: str | None = None
    recommendation_reason: str
    missing_assumptions: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Deterministic scenario estimate computed strictly from owner-supplied inputs, "
        "configured downtime rates, and inventory lead times. Verify quotes before ordering."
    )


# ---- 5. Multilingual Factory Copilot ----


class CopilotQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    language_code: Literal["en-IN", "hi-IN", "kn-IN"] = "en-IN"
    include_audio: bool = False


class CopilotResponse(BaseModel):
    query: str
    intent: str
    tool_used: str
    language_code: str
    answer_text: str
    data: dict[str, Any] = Field(default_factory=dict)
    sources: list[str] = Field(default_factory=list)
    llm_model: str
    llm_fallback_used: bool = False
    llm_latency_ms: float = 0.0
    audio_base64: str | None = None
    audio_codec: str = "wav"
    tts_fallback_used: bool = False
    tts_latency_ms: float = 0.0
    safety_notice: str = (
        "Read-only copilot grounded strictly in verified factory data. "
        "It cannot modify records, approve work orders, or authorize hazardous work."
    )


# ---- 6. Action Dispatch Pack (Human-Approved Vendor RFQ / Customer Notice / Handover) ----


class ActionPackRequest(BaseModel):
    language_code: Literal["en-IN", "hi-IN", "kn-IN"] = "en-IN"
    machine_code: str | None = None
    include_audio: bool = False
    use_translation: bool = True


class DispatchMessage(BaseModel):
    kind: Literal["vendor_rfq", "customer_delay_notice", "shift_handover"]
    title: str
    channel_hint: str
    language_code: str
    body_text: str
    translated_by: str = "template"
    source_refs: list[str] = Field(default_factory=list)
    requires_human_approval: bool = True


class ActionPackResponse(BaseModel):
    factory_id: str
    machine_filter: str | None = None
    language_code: str
    messages: list[DispatchMessage]
    audio_base64: str | None = None
    audio_codec: str = "wav"
    tts_fallback_used: bool = False
    safety_notice: str = (
        "Draft messages only. Human review and approval are REQUIRED before sending "
        "to any supplier, customer, or shift team. FactoryPilot never auto-sends messages."
    )

