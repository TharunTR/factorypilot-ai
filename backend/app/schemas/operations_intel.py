"""Schemas for Inflation/Margin Shield, Inventory & Production Jobs, and Customer Trends."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.intelligence import PrismQuestionResult

# ---- 1. Inflation & Margin Shield ----


class CostCategory(StrEnum):
    RAW_MATERIAL = "RAW_MATERIAL"
    FREIGHT = "FREIGHT"
    LABOR = "LABOR"
    ENERGY = "ENERGY"
    TOOLING = "TOOLING"
    PACKAGING = "PACKAGING"


class CostLineCreate(BaseModel):
    item_name: str = Field(..., min_length=2, max_length=120)
    category: CostCategory
    supplier_name: str = Field(default="Unspecified", max_length=120)
    baseline_unit_cost_inr: float = Field(..., gt=0, le=10_000_000)
    current_unit_cost_inr: float = Field(..., gt=0, le=10_000_000)
    monthly_volume: float = Field(..., gt=0, le=10_000_000)
    current_selling_price_inr: float | None = Field(default=None, gt=0, le=100_000_000)
    target_margin_percent: float = Field(default=20.0, ge=0, le=90)
    notes: str = Field(default="", max_length=500)


class CostLinePublic(BaseModel):
    id: str
    factory_id: str = "FAC-01"
    item_name: str
    category: CostCategory
    supplier_name: str
    baseline_unit_cost_inr: float
    current_unit_cost_inr: float
    monthly_volume: float
    unit_delta_inr: float
    inflation_percent: float
    monthly_cost_impact_inr: float
    current_selling_price_inr: float | None = None
    target_margin_percent: float
    suggested_selling_price_inr: float | None = None
    pass_through_increase_inr: float | None = None
    severity: str
    notes: str
    created_at: datetime


class InflationSummary(BaseModel):
    item_count: int
    total_baseline_monthly_inr: float
    total_current_monthly_inr: float
    total_monthly_impact_inr: float
    weighted_inflation_percent: float
    high_pressure_items: list[CostLinePublic]
    items: list[CostLinePublic]
    ai_insight: str | None = None
    ai_model: str | None = None
    data_label: str = "Computed strictly from owner-entered cost lines."


# ---- 2. Inventory & Production Project Control ----


class InventoryCategory(StrEnum):
    SPARE_PART = "SPARE_PART"
    RAW_MATERIAL = "RAW_MATERIAL"
    CONSUMABLE = "CONSUMABLE"


class StockHealth(StrEnum):
    CRITICAL_SHORTAGE = "CRITICAL_SHORTAGE"
    REORDER_SOON = "REORDER_SOON"
    HEALTHY = "HEALTHY"
    EXCESS_STOCK = "EXCESS_STOCK"


class InventoryItemCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=120)
    category: InventoryCategory
    supplier_name: str = Field(default="Unspecified", max_length=120)
    on_hand_qty: float = Field(..., ge=0, le=10_000_000)
    reorder_point: float = Field(..., ge=0, le=10_000_000)
    unit_cost_inr: float = Field(..., ge=0, le=10_000_000)
    avg_daily_usage: float = Field(default=0.0, ge=0, le=1_000_000)
    lead_time_days: int = Field(default=7, ge=0, le=365)


class InventoryItemUpdate(BaseModel):
    on_hand_qty: float | None = Field(default=None, ge=0, le=10_000_000)
    reorder_point: float | None = Field(default=None, ge=0, le=10_000_000)
    unit_cost_inr: float | None = Field(default=None, ge=0, le=10_000_000)
    avg_daily_usage: float | None = Field(default=None, ge=0, le=1_000_000)
    lead_time_days: int | None = Field(default=None, ge=0, le=365)


class InventoryItemPublic(BaseModel):
    id: str
    factory_id: str = "FAC-01"
    sku: str
    name: str
    category: InventoryCategory
    supplier_name: str
    on_hand_qty: float
    reorder_point: float
    unit_cost_inr: float
    avg_daily_usage: float
    lead_time_days: int
    days_of_cover: float | None = None
    stock_health: StockHealth
    inventory_value_inr: float
    recommended_order_qty: float
    estimated_po_cost_inr: float
    created_at: datetime


class ProductionJobCreate(BaseModel):
    job_code: str = Field(..., min_length=2, max_length=40)
    product_name: str = Field(..., min_length=2, max_length=120)
    machine_id: str | None = None
    target_qty: int = Field(..., ge=1, le=10_000_000)
    due_date: str = Field(..., min_length=4, max_length=32)
    required_skus: list[str] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=500)


class ProductionJobPublic(BaseModel):
    id: str
    factory_id: str = "FAC-01"
    job_code: str
    product_name: str
    machine_id: str | None = None
    machine_code: str | None = None
    target_qty: int
    due_date: str
    required_skus: list[str]
    risk_status: str
    risk_reasons: list[str]
    notes: str
    created_at: datetime


class InventoryOverviewResponse(BaseModel):
    total_items: int
    total_inventory_value_inr: float
    critical_shortage_count: int
    reorder_soon_count: int
    excess_stock_count: int
    at_risk_jobs_count: int
    items: list[InventoryItemPublic]
    jobs: list[ProductionJobPublic]
    ai_insight: str | None = None
    ai_model: str | None = None


# ---- 3. Customer Trends & Sentiment Intelligence ----


class FeedbackChannel(StrEnum):
    ECOMMERCE = "ECOMMERCE"
    SOCIAL = "SOCIAL"
    DIRECT = "DIRECT"
    DEALER = "DEALER"


class CustomerFeedbackCreate(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=120)
    channel: FeedbackChannel = FeedbackChannel.DIRECT
    text: str = Field(..., min_length=3, max_length=2000)
    rating: int | None = Field(default=None, ge=1, le=5)


class CustomerFeedbackPublic(BaseModel):
    id: str
    factory_id: str = "FAC-01"
    product_name: str
    channel: FeedbackChannel
    text: str
    rating: int | None = None
    sentiment: PrismQuestionResult | None = None
    topic: PrismQuestionResult | None = None
    action_signal: PrismQuestionResult | None = None
    model: str | None = None
    fallback_used: bool = False
    created_at: datetime


class TrendsSummaryResponse(BaseModel):
    total_reviews: int
    sentiment_counts: dict[str, int]
    topic_counts: dict[str, int]
    action_signal_counts: dict[str, int]
    negative_quality_alerts: list[str]
    feedback: list[CustomerFeedbackPublic]
    ai_insight: str | None = None
    ai_model: str | None = None
    note: str = "Sentiment and themes analyzed from submitted reviews via Sarvam Prism."


class AIInsightRequest(BaseModel):
    pillar: str = Field(..., pattern="^(inflation|inventory|trends)$")
    language_code: str = Field(default="en-IN", pattern="^(en-IN|hi-IN|kn-IN)$")


class AIInsightResponse(BaseModel):
    pillar: str
    insight_text: str
    model: str
    fallback_used: bool = False
    latency_ms: float = 0.0
