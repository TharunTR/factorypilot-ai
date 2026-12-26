"""Schemas for Sarvam Vision, EmbeddingGemma 2, Mayura v1, and Sarvam Prism."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

TranslateLangCode = Literal[
    "auto",
    "hi-IN",
    "en-IN",
    "bn-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
]

TranslateTargetCode = Literal[
    "hi-IN",
    "en-IN",
    "bn-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
]


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    source_language_code: TranslateLangCode = "auto"
    target_language_code: TranslateTargetCode = "hi-IN"
    mode: Literal[
        "formal", "modern-colloquial", "classic-colloquial", "code-mixed"
    ] = "modern-colloquial"


class TranslateResponse(BaseModel):
    translated_text: str
    source_language_code: str | None = None
    target_language_code: str
    mode: str
    model: str
    request_id: str | None = None
    latency_ms: float
    cache_hit: bool = False


class PrismQuestionResult(BaseModel):
    choice: str
    confidence: float
    probabilities: dict[str, float]


class PrismClassifyRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=4000)


class PrismClassifyResponse(BaseModel):
    incident_type: PrismQuestionResult
    review_queue: PrismQuestionResult
    model: str
    latency_ms: float
    cache_hit: bool = False
    safety_notice: str = (
        "Classification assists routing only. It does NOT determine machine safety, "
        "repair urgency authorization, or hazardous work clearance."
    )


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    machine_id: str | None = None
    exclude_work_order_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    include_manuals: bool = True
    include_work_orders: bool = True


class SemanticSearchHit(BaseModel):
    source_type: Literal["work_order", "manual"]
    source_id: str
    title: str
    machine_code: str | None = None
    snippet: str
    score: float


class SemanticSearchResponse(BaseModel):
    query: str
    model: str
    hits: list[SemanticSearchHit]
    indexed_documents: int
    latency_ms: float
    fallback_used: bool = False
    note: str | None = None


class ManualDocumentPublic(BaseModel):
    id: str
    factory_id: str
    machine_id: str | None = None
    machine_code: str | None = None
    filename: str
    mode: Literal["parse", "extract"]
    job_id: str | None = None
    status: str
    model: str
    extracted_text: str | None = None
    extracted_data: dict[str, Any] | None = None
    annotations: dict[str, Any] | None = None
    chunk_count: int = 0
    error_detail: str | None = None
    created_at: datetime
    updated_at: datetime
