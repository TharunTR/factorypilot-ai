"""Typed AI integration schemas for Saaras v4, Sarvam 105B, and Bulbul v4-flash."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class OperatingStatus(StrEnum):
    STOPPED = "STOPPED"
    RUNNING_DEGRADED = "RUNNING_DEGRADED"
    INTERMITTENT = "INTERMITTENT"
    UNKNOWN = "UNKNOWN"


class ProposedPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class SarvamHealthResponse(BaseModel):
    sarvam_configured: bool
    base_url: str
    models: dict[str, str]
    timeout_seconds: float
    max_retries: int


class TranscriptionResponse(BaseModel):
    transcript: str
    language_code: str | None = None
    language_probability: float | None = None
    mode: str
    model: str
    request_id: str | None = None
    latency_ms: float
    cache_hit: bool = False


class ExtractionRequest(BaseModel):
    report_text: str = Field(..., min_length=3, max_length=4000)
    known_machines: list[str] = Field(default_factory=list, max_length=50)
    language_hint: str | None = Field(default=None, max_length=16)


class BreakdownExtractionResult(BaseModel):
    """Structured extraction proposed by AI — always requires human confirmation."""

    machine_code_candidate: str | None = None
    reported_symptoms: list[str] = Field(default_factory=list)
    reported_operating_status: OperatingStatus = OperatingStatus.UNKNOWN
    context_notes: str | None = None
    proposed_priority: ProposedPriority = ProposedPriority.MEDIUM
    missing_fields: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    uncertainty_flags: list[str] = Field(default_factory=list)


class ExtractionResponse(BaseModel):
    extraction: BreakdownExtractionResult
    requires_clarification: bool
    model: str
    request_id: str | None = None
    latency_ms: float
    cache_hit: bool = False
    ai_notice: str = (
        "AI-generated proposal only. Operator confirmation and supervisor approval are required."
    )


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2500)
    language_code: Literal[
        "hi-IN",
        "en-IN",
        "bn-IN",
        "gu-IN",
        "kn-IN",
        "ml-IN",
        "mr-IN",
        "pa-IN",
        "ta-IN",
        "te-IN",
        "od-IN",
    ] = "en-IN"
    speaker: str | None = Field(default=None, max_length=64)
    output_audio_codec: Literal[
        "wav", "mp3", "aac", "flac", "linear16", "mulaw", "alaw", "opus"
    ] = "wav"
    speech_sample_rate: Literal[8000, 16000, 22050, 24000, 32000, 44100, 48000] = 22050
    pace: float = Field(default=1.0, ge=0.5, le=2.0)


class SpeakResponse(BaseModel):
    text: str
    language_code: str
    model: str
    speaker: str | None = None
    output_audio_codec: str
    audio_base64: str | None = None
    request_id: str | None = None
    latency_ms: float
    cache_hit: bool = False
    fallback_used: bool = False
    fallback_reason: str | None = None


class ProductCheckResult(BaseModel):
    product: str
    model: str
    ok: bool
    latency_ms: float | None = None
    request_id: str | None = None
    detail: str


class SmokeTestResponse(BaseModel):
    sarvam_configured: bool
    overall_ok: bool
    results: list[ProductCheckResult]
