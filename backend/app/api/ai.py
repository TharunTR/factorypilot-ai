"""Sarvam AI endpoints with content-hash caching to avoid duplicate API spend."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.api.deps import get_current_user, require_roles
from app.core.config import Settings, get_settings
from app.core.rate_limit import limit_ai_requests
from app.integrations.sarvam import (
    BulbulTTSService,
    SaarasSTTService,
    SarvamHTTPClient,
    SarvamLLMService,
)
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store
from app.schemas.ai import (
    ExtractionRequest,
    ExtractionResponse,
    ProductCheckResult,
    SarvamHealthResponse,
    SmokeTestResponse,
    SpeakRequest,
    SpeakResponse,
    TranscriptionResponse,
)
from app.schemas.domain import AIUsageSummary, UserRole

router = APIRouter(prefix="/ai", tags=["ai"])


def get_sarvam_client() -> SarvamHTTPClient:
    return SarvamHTTPClient(settings=get_settings())


def get_stt_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> SaarasSTTService:
    return SaarasSTTService(client)


def get_llm_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> SarvamLLMService:
    return SarvamLLMService(client)


def get_tts_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> BulbulTTSService:
    return BulbulTTSService(client)


def _raise_http_for_sarvam(exc: SarvamError) -> None:
    status_code = exc.status_code if exc.status_code and 400 <= exc.status_code <= 599 else 502
    raise HTTPException(
        status_code=status_code,
        detail={
            "message": exc.message,
            "code": exc.error_code or "sarvam_error",
            "request_id": exc.request_id,
            "retryable": exc.retryable,
        },
    ) from exc


@router.get("/health", response_model=SarvamHealthResponse)
def ai_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SarvamHealthResponse:
    """Return non-sensitive Sarvam AI configuration status."""
    return SarvamHealthResponse(
        sarvam_configured=settings.sarvam_configured,
        base_url=settings.sarvam_base_url,
        models={
            "stt": settings.sarvam_stt_model,
            "llm": settings.sarvam_llm_model,
            "tts": settings.sarvam_tts_model,
        },
        timeout_seconds=settings.sarvam_request_timeout_seconds,
        max_retries=settings.sarvam_max_retries,
    )


@router.get("/usage", response_model=AIUsageSummary)
def ai_usage(
    _user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> AIUsageSummary:
    """Return real measured Sarvam API calls vs. cache hits (no fabricated savings)."""
    return store.cost_saver.summary()


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def transcribe_audio(
    file: Annotated[UploadFile, File(...)],
    _user: Annotated[UserRecord, Depends(get_current_user)],
    stt: Annotated[SaarasSTTService, Depends(get_stt_service)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    mode: Annotated[str, Form()] = "codemix",
    language_code: Annotated[str | None, Form()] = None,
    keyterms: Annotated[str | None, Form()] = None,
) -> TranscriptionResponse:
    """Transcribe operator audio (<=30s) using Sarvam Saaras v4 with exact-hash cache."""
    file_bytes = await file.read()
    parsed_keyterms = (
        [term.strip() for term in keyterms.split(",") if term.strip()] if keyterms else None
    )
    meta = f"|{mode}|{language_code or ''}|{','.join(sorted(parsed_keyterms or []))}".encode()
    cache_key = store.cost_saver.hash_key("saaras", file_bytes + meta)
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        store.cost_saver.record_cache_hit("saaras", len(file_bytes))
        return cached.model_copy(update={"cache_hit": True, "latency_ms": 0.0})

    try:
        result = await stt.transcribe(
            file_bytes=file_bytes,
            filename=file.filename or "audio.wav",
            content_type=file.content_type or "application/octet-stream",
            language_code=language_code,
            mode=mode,
            keyterms=parsed_keyterms,
        )
    except SarvamError as exc:
        store.cost_saver.record_failure("saaras")
        _raise_http_for_sarvam(exc)

    store.cost_saver.record_live_call("saaras")
    store.cost_saver.set(cache_key, result)
    return result


@router.post(
    "/extract",
    response_model=ExtractionResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def extract_breakdown(
    payload: ExtractionRequest,
    _user: Annotated[UserRecord, Depends(get_current_user)],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> ExtractionResponse:
    """Extract structured breakdown info via Sarvam 105B with exact-hash caching."""
    cache_key = store.cost_saver.hash_key(
        "sarvam-105b",
        {
            "text": payload.report_text.strip(),
            "machines": sorted(payload.known_machines),
            "lang": payload.language_hint or "",
        },
    )
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        extraction, request_id = cached
        store.cost_saver.record_cache_hit("sarvam-105b", len(payload.report_text))
        return ExtractionResponse(
            extraction=extraction,
            requires_clarification=bool(
                extraction.missing_fields or extraction.clarification_questions
            ),
            model=settings.sarvam_llm_model,
            request_id=request_id,
            latency_ms=0.0,
            cache_hit=True,
        )

    try:
        extraction, request_id, latency_ms = await llm.extract_breakdown(
            report_text=payload.report_text,
            known_machines=payload.known_machines,
            language_hint=payload.language_hint,
        )
    except SarvamError as exc:
        store.cost_saver.record_failure("sarvam-105b")
        _raise_http_for_sarvam(exc)

    store.cost_saver.record_live_call("sarvam-105b")
    store.cost_saver.set(cache_key, (extraction, request_id))
    return ExtractionResponse(
        extraction=extraction,
        requires_clarification=bool(
            extraction.missing_fields or extraction.clarification_questions
        ),
        model=settings.sarvam_llm_model,
        request_id=request_id,
        latency_ms=latency_ms,
        cache_hit=False,
    )


@router.post(
    "/speak",
    response_model=SpeakResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def speak_text(
    payload: SpeakRequest,
    _user: Annotated[UserRecord, Depends(get_current_user)],
    tts: Annotated[BulbulTTSService, Depends(get_tts_service)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> SpeakResponse:
    """Synthesize spoken confirmation/status via Bulbul v4-flash with cache + text fallback."""
    cache_key = store.cost_saver.hash_key("bulbul", payload.model_dump())
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        store.cost_saver.record_cache_hit("bulbul", len(payload.text))
        return cached.model_copy(update={"cache_hit": True, "latency_ms": 0.0})

    try:
        result = await tts.synthesize(payload)
    except SarvamError as exc:
        store.cost_saver.record_failure("bulbul")
        _raise_http_for_sarvam(exc)

    if not result.fallback_used and result.audio_base64:
        store.cost_saver.record_live_call("bulbul")
        store.cost_saver.set(cache_key, result)
    else:
        store.cost_saver.record_failure("bulbul")
    return result


@router.post(
    "/smoke-test",
    response_model=SmokeTestResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def run_smoke_test(
    _user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    tts: Annotated[BulbulTTSService, Depends(get_tts_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SmokeTestResponse:
    """Run live verification calls against Sarvam 105B and Bulbul v4-flash."""
    if not settings.sarvam_configured:
        return SmokeTestResponse(
            sarvam_configured=False,
            overall_ok=False,
            results=[
                ProductCheckResult(
                    product="configuration",
                    model="env",
                    ok=False,
                    detail="SARVAM_API_KEY is not set in .env. Add your key and retry.",
                )
            ],
        )

    results: list[ProductCheckResult] = []
    try:
        extraction, req_id, latency_ms = await llm.extract_breakdown(
            report_text="CNC-04 spindle is making a grinding noise and the machine is stopped.",
            known_machines=["CNC-04", "VMC-02"],
            language_hint="en-IN",
        )
        results.append(
            ProductCheckResult(
                product="sarvam-105b",
                model=settings.sarvam_llm_model,
                ok=True,
                latency_ms=latency_ms,
                request_id=req_id,
                detail=(
                    f"machine={extraction.machine_code_candidate}, "
                    f"status={extraction.reported_operating_status.value}, "
                    f"symptoms={len(extraction.reported_symptoms)}"
                ),
            )
        )
    except SarvamError as exc:
        results.append(
            ProductCheckResult(
                product="sarvam-105b",
                model=settings.sarvam_llm_model,
                ok=False,
                request_id=exc.request_id,
                detail=f"{exc.error_code or exc.status_code}: {exc.message}",
            )
        )

    tts_res = await tts.synthesize(
        SpeakRequest(
            text="FactoryPilot AI report received for CNC 04.",
            language_code="en-IN",
            output_audio_codec="wav",
        )
    )
    if not tts_res.fallback_used and tts_res.audio_base64:
        results.append(
            ProductCheckResult(
                product="bulbul",
                model=settings.sarvam_tts_model,
                ok=True,
                latency_ms=tts_res.latency_ms,
                request_id=tts_res.request_id,
                detail=f"Audio generated ({len(tts_res.audio_base64)} base64 chars, wav).",
            )
        )
    else:
        results.append(
            ProductCheckResult(
                product="bulbul",
                model=settings.sarvam_tts_model,
                ok=False,
                latency_ms=tts_res.latency_ms,
                request_id=tts_res.request_id,
                detail=tts_res.fallback_reason or "TTS fallback triggered without audio.",
            )
        )

    results.append(
        ProductCheckResult(
            product="saaras",
            model=settings.sarvam_stt_model,
            ok=False,
            detail="Skipped — upload a <=30s audio clip via POST /api/v1/ai/transcribe to verify.",
        )
    )

    overall_ok = all(r.ok for r in results if r.product in ("sarvam-105b", "bulbul"))
    return SmokeTestResponse(
        sarvam_configured=True,
        overall_ok=overall_ok,
        results=results,
    )
