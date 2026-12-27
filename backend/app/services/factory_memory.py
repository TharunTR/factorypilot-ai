"""Factory Memory Engine: unified recall over breakdowns, repair notes, manuals & spares."""

import hashlib
from typing import Any

from app.core.config import Settings
from app.integrations.sarvam import EmbeddingGemmaService
from app.integrations.sarvam.embeddings import cosine_similarity
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord
from app.schemas.domain import UserRole
from app.schemas.manufacturing_intel import (
    FactoryMemoryHit,
    FactoryMemoryRequest,
    FactoryMemoryResponse,
)


def _keyword_score(query: str, text: str) -> float:
    q_tokens = {tok for tok in query.lower().replace("?", " ").split() if len(tok) > 1}
    if not q_tokens:
        return 0.0
    t_low = text.lower()
    matches = sum(1 for tok in q_tokens if tok in t_low)
    return round(matches / len(q_tokens), 4)


def _format_parts(parts_used: list[Any], required_skus: list[str]) -> list[str]:
    out: list[str] = []
    for p in parts_used:
        if isinstance(p, dict):
            out.append(f"{p.get('sku')} (x{p.get('qty')})")
        else:
            out.append(f"{p.sku} (x{p.qty})")
    if not out:
        out.extend(required_skus)
    return out


async def search_factory_memory(
    *,
    store: InMemoryFactoryStore,
    user: UserRecord,
    payload: FactoryMemoryRequest,
    embedder: EmbeddingGemmaService,
    settings: Settings,
) -> FactoryMemoryResponse:
    """Search institutional factory memory across breakdowns, repair notes, manuals & spares."""
    # (cache_key, source_type, source_id, machine_code, title, snippet, resolution, parts)
    entries: list[tuple[str, str, str, str | None, str, str, str | None, list[str]]] = []

    if payload.include_work_orders:
        for wo in store.work_orders.values():
            if wo.factory_id != user.factory_id:
                continue
            if user.role == UserRole.OPERATOR and wo.reporter_id != user.id:
                continue
            if payload.machine_id and wo.machine_id != payload.machine_id:
                continue
            machine = store.machines.get(wo.machine_id) if wo.machine_id else None
            m_code = machine.machine_code if machine else None
            parts = _format_parts(wo.parts_used, wo.required_part_skus)
            notes_text = " ".join(act.notes for act in wo.activities if act.notes)
            combined = " | ".join(
                filter(
                    None,
                    [
                        m_code or "",
                        wo.transcript_corrected or wo.original_report_text,
                        ", ".join(wo.reported_symptoms),
                        wo.work_performed_summary or "",
                        wo.technician_notes or "",
                        notes_text,
                        "Parts: " + ", ".join(parts) if parts else "",
                    ],
                )
            )
            digest = hashlib.sha256(combined.encode("utf-8")).hexdigest()[:16]
            source_type = "repair_note" if wo.work_performed_summary else "work_order"
            entries.append(
                (
                    f"mem:{wo.id}:{digest}",
                    source_type,
                    wo.id,
                    m_code,
                    f"{wo.id} ({wo.status.value})",
                    combined,
                    wo.work_performed_summary,
                    parts,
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
                digest = hashlib.sha256(chunk.encode("utf-8")).hexdigest()[:12]
                entries.append(
                    (
                        f"mem:doc:{doc.id}:{idx}:{digest}",
                        "manual",
                        doc.id,
                        m_code,
                        f"{doc.filename} (#{idx + 1})",
                        chunk,
                        None,
                        [],
                    )
                )

    if payload.include_spare_parts:
        for inv in store.inventory_items.values():
            if inv.factory_id != user.factory_id:
                continue
            text = (
                f"{inv.sku} {inv.name} ({inv.category.value}) "
                f"Supplier: {inv.supplier_name}. On hand: {inv.on_hand_qty}, "
                f"Health: {inv.stock_health.value}, Lead time: {inv.lead_time_days}d."
            )
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
            entries.append(
                (
                    f"mem:inv:{inv.id}:{digest}",
                    "spare_part",
                    inv.id,
                    None,
                    f"{inv.sku} · {inv.name}",
                    text,
                    None,
                    [inv.sku],
                )
            )

    if not entries:
        return FactoryMemoryResponse(
            question=payload.question,
            model=settings.sarvam_embedding_model,
            indexed_records=0,
            hits=[],
            synthesized_answer=(
                "No historical breakdowns, repair notes, machine manuals, or spare-part records "
                "are indexed yet."
            ),
            note="Create breakdown reports, upload manuals, or add spare parts to build memory.",
        )

    fallback_used = False
    latency_ms = 0.0
    scored: list[
        tuple[float, tuple[str, str, str, str | None, str, str, str | None, list[str]]]
    ] = []

    if settings.sarvam_configured:
        try:
            missing_idx = [i for i, e in enumerate(entries) if e[0] not in store.embeddings]
            if missing_idx:
                vecs, lat = await embedder.embed_texts(
                    [entries[i][5] for i in missing_idx], is_query=False
                )
                store.cost_saver.record_live_call("embeddinggemma-2")
                latency_ms += lat
                for idx, vec in zip(missing_idx, vecs, strict=True):
                    store.embeddings[entries[idx][0]] = vec
            else:
                store.cost_saver.record_cache_hit("embeddinggemma-2", len(entries))

            q_key = store.cost_saver.hash_key("emb-q", payload.question.strip().lower())
            q_vec = store.cost_saver.get(q_key)
            if q_vec is None:
                q_vecs, q_lat = await embedder.embed_texts([payload.question], is_query=True)
                q_vec = q_vecs[0]
                store.cost_saver.record_live_call("embeddinggemma-2")
                store.cost_saver.set(q_key, q_vec)
                latency_ms += q_lat
            else:
                store.cost_saver.record_cache_hit("embeddinggemma-2", len(payload.question))

            for e in entries:
                scored.append((round(cosine_similarity(q_vec, store.embeddings[e[0]]), 4), e))
        except SarvamError:
            fallback_used = True
            store.cost_saver.record_failure("embeddinggemma-2")
            for e in entries:
                scored.append((_keyword_score(payload.question, e[5]), e))
    else:
        fallback_used = True
        for e in entries:
            scored.append((_keyword_score(payload.question, e[5]), e))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    hits = [
        FactoryMemoryHit(
            source_type=e[1],  # type: ignore[arg-type]
            source_id=e[2],
            machine_code=e[3],
            title=e[4],
            snippet=e[5][:280],
            resolution_summary=e[6],
            parts_used=e[7],
            score=score,
        )
        for score, e in scored[: payload.top_k]
    ]

    top = hits[0]
    resolution_part = (
        f" Previous repair note: {top.resolution_summary}" if top.resolution_summary else ""
    )
    answer = (
        f"Found {len(hits)} related record(s) across {len(entries)} indexed factory items. "
        f"Closest match: {top.title} (score {round(top.score * 100, 1)}%).{resolution_part}"
    )

    return FactoryMemoryResponse(
        question=payload.question,
        model="keyword-fallback" if fallback_used else settings.sarvam_embedding_model,
        indexed_records=len(entries),
        hits=hits,
        synthesized_answer=answer,
        fallback_used=fallback_used,
        latency_ms=round(latency_ms, 2),
        note=(
            "Keyword fallback used (EmbeddingGemma 2 unavailable or not configured)."
            if fallback_used
            else "Semantic retrieval powered by EmbeddingGemma 2 over verified factory records."
        ),
    )
