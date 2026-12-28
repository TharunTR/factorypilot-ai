"""Intelligence API: Sarvam Vision, EmbeddingGemma 2 search, Mayura translate, Prism classify."""

import hashlib
import json
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.ai import get_sarvam_client
from app.api.deps import get_current_user, require_roles
from app.core.config import Settings, get_settings
from app.integrations.sarvam import (
    EmbeddingGemmaService,
    MayuraTranslateService,
    SarvamHTTPClient,
    SarvamPrismService,
    SarvamVisionService,
)
from app.integrations.sarvam.embeddings import cosine_similarity
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import (
    InMemoryFactoryStore,
    ManualDocumentRecord,
    UserRecord,
    get_store,
    utc_now,
)
from app.schemas.domain import UserRole
from app.schemas.intelligence import (
    ManualDocumentPublic,
    PrismClassifyRequest,
    PrismClassifyResponse,
    SemanticSearchHit,
    SemanticSearchRequest,
    SemanticSearchResponse,
    TranslateRequest,
    TranslateResponse,
)

router = APIRouter(prefix="/intel", tags=["intelligence"])


def get_vision_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> SarvamVisionService:
    return SarvamVisionService(client)


def get_embedding_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> EmbeddingGemmaService:
    return EmbeddingGemmaService(client)


def get_translate_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> MayuraTranslateService:
    return MayuraTranslateService(client)


def get_prism_service(
    client: Annotated[SarvamHTTPClient, Depends(get_sarvam_client)],
) -> SarvamPrismService:
    return SarvamPrismService(client)


def _raise_http(exc: SarvamError) -> None:
    code = exc.status_code if exc.status_code and 400 <= exc.status_code <= 599 else 502
    raise HTTPException(
        status_code=code,
        detail={
            "message": exc.message,
            "code": exc.error_code or "sarvam_error",
            "request_id": exc.request_id,
            "retryable": exc.retryable,
        },
    ) from exc


def _chunk_text(text: str, max_chars: int = 500) -> list[str]:
    clean = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    for para in clean:
        for start in range(0, len(para), max_chars):
            piece = para[start : start + max_chars].strip()
            if piece:
                chunks.append(piece)
    return chunks[:40]


def _extract_result_text_and_data(
    results: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None, dict[str, Any] | None]:
    annotations = (
        results.get("annotations") if isinstance(results.get("annotations"), dict) else None
    )
    for key in ("markdown", "content", "text", "parsed_text"):
        val = results.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip(), None, annotations
    extracted = (
        results.get("extracted_data")
        or results.get("result")
        or results.get("data")
        or results.get("results")
    )
    if isinstance(extracted, dict):
        return json.dumps(extracted, ensure_ascii=False, indent=2), extracted, annotations
    if isinstance(extracted, list):
        data_dict = {"items": extracted}
        return json.dumps(data_dict, ensure_ascii=False, indent=2), data_dict, annotations
    return json.dumps(results, ensure_ascii=False, indent=2), results, annotations


# ---- 1. Sarvam Vision — Machine Manuals & Scanned Maintenance Records ----


@router.get("/manuals", response_model=list[ManualDocumentPublic])
def list_manuals(
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> list[ManualDocumentPublic]:
    docs = [d for d in store.manuals.values() if d.factory_id == user.factory_id]
    docs.sort(key=lambda d: d.created_at, reverse=True)
    return [store.to_manual_public(d) for d in docs]


@router.post("/manuals/upload", response_model=ManualDocumentPublic, status_code=201)
async def upload_manual(
    file: Annotated[UploadFile, File(...)],
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    vision: Annotated[SarvamVisionService, Depends(get_vision_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    machine_id: Annotated[str | None, Form()] = None,
    mode: Annotated[Literal["parse", "extract"], Form()] = "extract",
) -> ManualDocumentPublic:
    if machine_id and store.get_machine(user.factory_id, machine_id) is None:
        raise HTTPException(status_code=400, detail="Unknown machine_id for this factory.")

    file_bytes = await file.read()
    filename = file.filename or "manual.pdf"
    try:
        job_id, job_status, _latency = await vision.start_job(
            file_bytes=file_bytes,
            filename=filename,
            content_type=file.content_type or "application/pdf",
            mode=mode,
        )
    except SarvamError as exc:
        store.cost_saver.record_failure("sarvam-vision")
        _raise_http(exc)

    store.cost_saver.record_live_call("sarvam-vision")
    now = utc_now()
    doc = ManualDocumentRecord(
        id=f"DOC-{uuid.uuid4().hex[:8].upper()}",
        factory_id=user.factory_id,
        machine_id=machine_id or None,
        filename=filename,
        mode=mode,
        job_id=job_id,
        status=job_status,
        model=settings.sarvam_vision_model,
        created_at=now,
        updated_at=now,
    )
    store.manuals[doc.id] = doc
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="MANUAL_UPLOADED",
        entity_type="manual",
        entity_id=doc.id,
        payload={"filename": filename, "mode": mode, "job_id": job_id, "machine_id": machine_id},
    )
    return store.to_manual_public(doc)


@router.get("/manuals/{doc_id}/refresh", response_model=ManualDocumentPublic)
async def refresh_manual_status(
    doc_id: str,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    vision: Annotated[SarvamVisionService, Depends(get_vision_service)],
) -> ManualDocumentPublic:
    doc = store.manuals.get(doc_id)
    if doc is None or doc.factory_id != user.factory_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if not doc.job_id:
        return store.to_manual_public(doc)

    if doc.status not in ("completed", "partially_completed", "failed", "rejected"):
        try:
            new_status, _raw = await vision.get_status(doc.job_id)
            doc.status = new_status
            doc.updated_at = utc_now()
            if new_status in ("completed", "partially_completed"):
                results = await vision.get_results(doc.job_id)
                text, data, annotations = _extract_result_text_and_data(results)
                doc.extracted_text = text
                doc.extracted_data = data
                doc.annotations = annotations
                doc.chunks = _chunk_text(text) if text else []
        except SarvamError as exc:
            doc.error_detail = exc.message
            store.cost_saver.record_failure("sarvam-vision")
    return store.to_manual_public(doc)


# ---- 2. EmbeddingGemma 2 — Semantic Maintenance & Manual Search ----


def _keyword_fallback_score(query: str, text: str) -> float:
    q_tokens = {tok for tok in query.lower().split() if len(tok) > 1}
    if not q_tokens:
        return 0.0
    t_lower = text.lower()
    matches = sum(1 for tok in q_tokens if tok in t_lower)
    return round(matches / len(q_tokens), 4)


@router.post("/search", response_model=SemanticSearchResponse)
async def semantic_search(
    payload: SemanticSearchRequest,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    embedder: Annotated[EmbeddingGemmaService, Depends(get_embedding_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SemanticSearchResponse:
    """Search historical work orders and digitized machine manuals by meaning."""
    candidates: list[tuple[str, str, str, str | None, str, str]] = []
    # Tuple: (cache_key, source_type, source_id, machine_code, title, text)
    if payload.include_work_orders:
        for wo in store.work_orders.values():
            if wo.factory_id != user.factory_id:
                continue
            if payload.exclude_work_order_id and wo.id == payload.exclude_work_order_id:
                continue
            if payload.machine_id and wo.machine_id != payload.machine_id:
                continue
            machine = store.machines.get(wo.machine_id) if wo.machine_id else None
            m_code = machine.machine_code if machine else None
            text = " | ".join(
                filter(
                    None,
                    [
                        m_code or "",
                        wo.transcript_corrected or wo.original_report_text,
                        ", ".join(wo.reported_symptoms),
                        wo.work_performed_summary or "",
                    ],
                )
            )
            text_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            candidates.append(
                (
                    f"wo:{wo.id}:{text_digest}",
                    "work_order",
                    wo.id,
                    m_code,
                    f"{wo.id} ({wo.status.value})",
                    text,
                )
            )

    if payload.include_manuals:
        for doc in store.manuals.values():
            if doc.factory_id != user.factory_id:
                continue
            if payload.machine_id and doc.machine_id != payload.machine_id:
                continue
            machine = store.machines.get(doc.machine_id) if doc.machine_id else None
            m_code = machine.machine_code if machine else None
            for idx, chunk in enumerate(doc.chunks):
                candidates.append(
                    (
                        f"doc:{doc.id}:{idx}",
                        "manual",
                        doc.id,
                        m_code,
                        f"{doc.filename} (#{idx + 1})",
                        chunk,
                    )
                )

    if not candidates:
        return SemanticSearchResponse(
            query=payload.query,
            model=settings.sarvam_embedding_model,
            hits=[],
            indexed_documents=0,
            latency_ms=0.0,
            note=(
                "No work orders or digitized manuals indexed yet. "
                "Create reports or upload manuals first."
            ),
        )

    fallback_used = False
    latency_ms = 0.0
    scored: list[tuple[float, tuple[str, str, str, str | None, str, str]]] = []

    try:
        missing_idx = [i for i, c in enumerate(candidates) if c[0] not in store.embeddings]
        if missing_idx:
            texts_to_embed = [candidates[i][5] for i in missing_idx]
            doc_vecs, doc_lat = await embedder.embed_texts(texts_to_embed, is_query=False)
            store.cost_saver.record_live_call("embeddinggemma-2")
            latency_ms += doc_lat
            for idx, vec in zip(missing_idx, doc_vecs, strict=True):
                store.embeddings[candidates[idx][0]] = vec
        else:
            store.cost_saver.record_cache_hit("embeddinggemma-2", len(candidates))

        q_key = store.cost_saver.hash_key("emb-q", payload.query.strip().lower())
        q_vec = store.cost_saver.get(q_key)
        if q_vec is None:
            q_vecs, q_lat = await embedder.embed_texts([payload.query], is_query=True)
            q_vec = q_vecs[0]
            store.cost_saver.record_live_call("embeddinggemma-2")
            store.cost_saver.set(q_key, q_vec)
            latency_ms += q_lat
        else:
            store.cost_saver.record_cache_hit("embeddinggemma-2", len(payload.query))

        for c in candidates:
            sim = cosine_similarity(q_vec, store.embeddings[c[0]])
            scored.append((round(sim, 4), c))
    except SarvamError:
        fallback_used = True
        store.cost_saver.record_failure("embeddinggemma-2")
        for c in candidates:
            scored.append((_keyword_fallback_score(payload.query, c[5]), c))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    hits = [
        SemanticSearchHit(
            source_type=c[1],  # type: ignore[arg-type]
            source_id=c[2],
            machine_code=c[3],
            title=c[4],
            snippet=c[5][:280],
            score=score,
        )
        for score, c in scored[: payload.top_k]
    ]
    return SemanticSearchResponse(
        query=payload.query,
        model=settings.sarvam_embedding_model,
        hits=hits,
        indexed_documents=len(candidates),
        latency_ms=round(latency_ms, 2),
        fallback_used=fallback_used,
        note="Keyword fallback used because EmbeddingGemma 2 was unavailable."
        if fallback_used
        else None,
    )


# ---- 3. Mayura v1 — Operational Translation ----


@router.post("/translate", response_model=TranslateResponse)
async def translate_text(
    payload: TranslateRequest,
    _user: Annotated[UserRecord, Depends(get_current_user)],
    translator: Annotated[MayuraTranslateService, Depends(get_translate_service)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> TranslateResponse:
    cache_key = store.cost_saver.hash_key("mayura", payload.model_dump())
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        store.cost_saver.record_cache_hit("mayura", len(payload.text))
        return cached.model_copy(update={"cache_hit": True, "latency_ms": 0.0})

    try:
        res = await translator.translate(payload)
    except SarvamError as exc:
        store.cost_saver.record_failure("mayura")
        _raise_http(exc)

    store.cost_saver.record_live_call("mayura")
    store.cost_saver.set(cache_key, res)
    return res


# ---- 4. Sarvam Prism — Lightweight Decision Classification ----


@router.post("/classify", response_model=PrismClassifyResponse)
async def classify_incident(
    payload: PrismClassifyRequest,
    _user: Annotated[UserRecord, Depends(get_current_user)],
    prism: Annotated[SarvamPrismService, Depends(get_prism_service)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> PrismClassifyResponse:
    cache_key = store.cost_saver.hash_key("sarvam-prism", payload.text.strip().lower())
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        store.cost_saver.record_cache_hit("sarvam-prism", len(payload.text))
        return cached.model_copy(update={"cache_hit": True, "latency_ms": 0.0})

    try:
        res = await prism.classify(payload.text)
    except SarvamError as exc:
        store.cost_saver.record_failure("sarvam-prism")
        _raise_http(exc)

    store.cost_saver.record_live_call("sarvam-prism")
    store.cost_saver.set(cache_key, res)
    return res
