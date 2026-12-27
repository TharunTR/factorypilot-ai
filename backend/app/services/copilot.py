"""Controlled read-only Multilingual Factory Copilot (no unrestricted LLM DB access)."""

from typing import Any

from app.core.config import Settings
from app.integrations.sarvam import BulbulTTSService, EmbeddingGemmaService, SarvamLLMService
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord
from app.schemas.ai import SpeakRequest
from app.schemas.domain import UserRole
from app.schemas.manufacturing_intel import (
    CopilotQueryRequest,
    CopilotResponse,
    FactoryMemoryRequest,
)
from app.schemas.operations_intel import StockHealth
from app.services.command_center import build_command_center
from app.services.early_warnings import build_early_warnings
from app.services.factory_memory import search_factory_memory

_MANAGEMENT_ROLES = {UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN}


def _detect_intent(query: str) -> str:
    q = query.lower()
    if any(k in q for k in ("briefing", "handover", "summary", "ಸಾರಾಂಶ", "सारांश")):
        return "shift_briefing"
    if any(
        k in q
        for k in ("downtime", "longest", "highest", "stopped", "ಡೌನ್‌ಟೈಮ್", "डाउनटाइम")
    ):
        return "top_downtime_machines"
    if any(
        k in q
        for k in (
            "spare",
            "low stock",
            "shortage",
            "inventory",
            "part",
            "स्टॉक",
            "ಕಡಿಮೆ",
        )
    ):
        return "low_stock_parts"
    if any(
        k in q
        for k in (
            "financial",
            "cost",
            "impact",
            "money",
            "inr",
            "rupee",
            "₹",
            "loss",
            "खर्च",
            "ವೆಚ್ಚ",
        )
    ):
        return "financial_impact"
    if any(
        k in q
        for k in ("warning", "recurring", "repeat", "pattern", "interval", "बार-बार", "ಪುನರಾವರ್ತಿತ")
    ):
        return "early_warnings"
    if any(
        k in q
        for k in ("before", "history", "similar", "previous", "manual", "vibration", "experienced")
    ):
        return "factory_memory"
    return "connected_impact"


def _format_fallback(intent: str, data: dict[str, Any], lang: str) -> str:
    if intent == "low_stock_parts":
        cnt = data.get("shortage_count", 0)
        skus = ", ".join(item["sku"] for item in data.get("items", [])[:5]) or "none"
        if lang == "hi-IN":
            return f"अभी {cnt} स्पेयर पार्ट कम स्टॉक में हैं: {skus}।"
        if lang == "kn-IN":
            return f"ಪ್ರಸ್ತುತ {cnt} ಸ್ಪೇರ್ ಪಾರ್ಟ್‌ಗಳು ಕಡಿಮೆ ಸ್ಟಾಕ್‌ನಲ್ಲಿವೆ: {skus}."
        return f"There are {cnt} spare part(s) currently low or out of stock: {skus}."

    if intent == "top_downtime_machines":
        top = data.get("machines", [])
        if not top:
            return "No measured downtime records exist yet."
        first = top[0]
        if lang == "hi-IN":
            return (
                f"सबसे ज़्यादा डाउनटाइम {first['machine_code']} का रहा: "
                f"{first['downtime_minutes']} मिनट ({first['work_order_count']} वर्क ऑर्डर)।"
            )
        if lang == "kn-IN":
            return (
                f"ಅತಿ ಹೆಚ್ಚು ಡೌನ್‌ಟೈಮ್ {first['machine_code']} ಯಂತ್ರದಲ್ಲಿದೆ: "
                f"{first['downtime_minutes']} ನಿಮಿಷಗಳು ({first['work_order_count']} ವರ್ಕ್ ಆರ್ಡರ್‌ಗಳು)."
            )
        return (
            f"Highest measured downtime is on {first['machine_code']} with "
            f"{first['downtime_minutes']} minutes across {first['work_order_count']} work order(s)."
        )

    if intent == "financial_impact":
        dt_cost = data.get("estimated_downtime_cost_inr")
        po_cost = data.get("estimated_po_exposure_inr", 0.0)
        inf_impact = data.get("monthly_inflation_impact_inr", 0.0)
        dt_txt = f"INR {dt_cost:,.2f}" if dt_cost is not None else "not configured"
        if lang == "hi-IN":
            return (
                f"डाउनटाइम अनुमानित लागत {dt_txt}, खरीद एक्सपोज़र INR {po_cost:,.2f}, "
                f"और मासिक महंगाई प्रभाव INR {inf_impact:,.2f} है।"
            )
        if lang == "kn-IN":
            return (
                f"ಡೌನ್‌ಟೈಮ್ ಅಂದಾಜು ವೆಚ್ಚ {dt_txt}, ಖರೀದಿ ವೆಚ್ಚ INR {po_cost:,.2f}, "
                f"ಮತ್ತು ಮಾಸಿಕ ಹಣದುಬ್ಬರ ಪರಿಣಾಮ INR {inf_impact:,.2f}."
            )
        return (
            f"Estimated downtime cost is {dt_txt}, procurement PO exposure is "
            f"INR {po_cost:,.2f}, and monthly tracked inflation impact is INR {inf_impact:,.2f}."
        )

    if intent == "early_warnings":
        cnt = data.get("total_signals", 0)
        flagged = ", ".join(data.get("machines_flagged", [])) or "none"
        return (
            f"Early warning analysis detected {cnt} historical-pattern signal(s). "
            f"Flagged machines: {flagged}."
        )

    if intent == "factory_memory":
        return str(data.get("synthesized_answer") or "No matching memory records found.")

    if intent == "shift_briefing":
        open_wo = data.get("open_work_orders", 0)
        short = data.get("shortage_or_reorder_skus", 0)
        risk = data.get("overall_risk_level", "STABLE")
        if lang == "kn-IN":
            return (
                f"ಶಿಫ್ಟ್ ಸಾರಾಂಶ: ಒಟ್ಟು ಅಪಾಯ ಮಟ್ಟ {risk}. "
                f"{open_wo} ತೆರೆದ ವರ್ಕ್ ಆರ್ಡರ್‌ಗಳಿವೆ ಮತ್ತು {short} ಸ್ಪೇರ್ ಪಾರ್ಟ್‌ಗಳು ಕಡಿಮೆ ಇವೆ."
            )
        if lang == "hi-IN":
            return (
                f"शिफ्ट सारांश: समग्र जोखिम स्तर {risk}। "
                f"{open_wo} खुले वर्क ऑर्डर हैं और {short} स्पेयर पार्ट कम हैं।"
            )
        return (
            f"Shift briefing: overall risk is {risk}, with {open_wo} open work order(s) "
            f"and {short} spare-part shortage(s)."
        )

    return (
        f"Overall risk is {data.get('overall_risk_level', 'STABLE')} with "
        f"{data.get('open_work_orders', 0)} open work order(s) and "
        f"{data.get('at_risk_production_jobs', 0)} at-risk production job(s)."
    )


async def run_factory_copilot(
    *,
    store: InMemoryFactoryStore,
    user: UserRecord,
    payload: CopilotQueryRequest,
    llm: SarvamLLMService,
    tts: BulbulTTSService,
    embedder: EmbeddingGemmaService,
    settings: Settings,
) -> CopilotResponse:
    """Dispatch query to a safe, RBAC-checked read-only tool and return grounded response."""
    intent = _detect_intent(payload.query)
    # Enforce role-based access to management/financial tools.
    if (
        intent in ("financial_impact", "shift_briefing", "connected_impact")
        and user.role not in _MANAGEMENT_ROLES
    ):
        intent = "factory_memory"

    fid = user.factory_id
    sources: list[str] = []
    data: dict[str, Any] = {}
    tool_used = intent

    if intent == "low_stock_parts":
        short_items = [
            {
                "sku": i.sku,
                "name": i.name,
                "on_hand_qty": i.on_hand_qty,
                "stock_health": i.stock_health.value,
                "recommended_order_qty": i.recommended_order_qty,
                "estimated_po_cost_inr": i.estimated_po_cost_inr,
            }
            for i in store.inventory_items.values()
            if i.factory_id == fid
            and i.stock_health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON)
        ]
        data = {"shortage_count": len(short_items), "items": short_items}
        sources = [i["sku"] for i in short_items]

    elif intent == "top_downtime_machines":
        by_machine: dict[str, dict[str, Any]] = {}
        for wo in store.work_orders.values():
            if wo.factory_id != fid or not wo.machine_id:
                continue
            m = store.machines.get(wo.machine_id)
            code = m.machine_code if m else wo.machine_id
            dt = store.compute_downtime(wo)
            bucket = by_machine.setdefault(
                code,
                {"machine_code": code, "downtime_minutes": 0.0, "work_order_count": 0},
            )
            bucket["downtime_minutes"] = round(
                bucket["downtime_minutes"] + (dt.total_downtime_minutes or 0.0), 2
            )
            bucket["work_order_count"] += 1
        ranked = sorted(
            by_machine.values(),
            key=lambda x: (x["downtime_minutes"], x["work_order_count"]),
            reverse=True,
        )
        data = {"machines": ranked[:5]}
        sources = [r["machine_code"] for r in ranked[:5]]

    elif intent == "financial_impact":
        cc = build_command_center(store, fid)
        monthly_inf = round(
            sum(
                c.monthly_cost_impact_inr
                for c in store.cost_lines.values()
                if c.factory_id == fid
            ),
            2,
        )
        data = {
            "estimated_downtime_cost_inr": cc["domains"]["cost_intelligence"][
                "estimated_downtime_cost_inr"
            ],
            "estimated_po_exposure_inr": cc["domains"]["inventory"]["estimated_po_exposure_inr"],
            "monthly_inflation_impact_inr": monthly_inf,
            "open_work_orders": cc["domains"]["maintenance"]["open_work_orders"],
        }
        sources = [c["work_order_id"] for c in cc["chains"][:5]]

    elif intent == "early_warnings":
        ew = build_early_warnings(store, fid)
        data = ew.model_dump()
        sources = ew.machines_flagged

    elif intent == "factory_memory":
        mem = await search_factory_memory(
            store=store,
            user=user,
            payload=FactoryMemoryRequest(question=payload.query, top_k=5),
            embedder=embedder,
            settings=settings,
        )
        data = {
            "indexed_records": mem.indexed_records,
            "synthesized_answer": mem.synthesized_answer,
            "hits": [h.model_dump() for h in mem.hits],
        }
        sources = [h.source_id for h in mem.hits]

    else:
        # shift_briefing or connected_impact
        cc = build_command_center(store, fid)
        data = {
            "overall_risk_level": cc["overall_risk_level"],
            "open_work_orders": cc["domains"]["maintenance"]["open_work_orders"],
            "shortage_or_reorder_skus": cc["domains"]["inventory"]["shortage_or_reorder_skus"],
            "estimated_po_exposure_inr": cc["domains"]["inventory"]["estimated_po_exposure_inr"],
            "at_risk_production_jobs": cc["domains"]["market_intelligence"][
                "at_risk_production_jobs"
            ],
        }
        sources = [c["work_order_id"] for c in cc["chains"][:5]]

    # Synthesize concise grounded answer via Sarvam 105B-conversations (with fallback).
    answer_text: str
    llm_model = "deterministic-fallback"
    llm_fallback = False
    llm_latency = 0.0
    if settings.sarvam_configured:
        try:
            text, _req_id, llm_latency = await llm.generate_ops_insight(
                pillar=intent,
                stats_snapshot={"query": payload.query, "tool": tool_used, "data": data},
                language_code=payload.language_code,
            )
            answer_text = text
            llm_model = settings.sarvam_llm_conversations_model
            store.cost_saver.record_live_call("sarvam-105b")
        except SarvamError:
            store.cost_saver.record_failure("sarvam-105b")
            llm_fallback = True
            answer_text = _format_fallback(intent, data, payload.language_code)
    else:
        llm_fallback = True
        answer_text = _format_fallback(intent, data, payload.language_code)

    # Optional spoken response via Bulbul v4-flash.
    audio_b64: str | None = None
    tts_fallback = False
    tts_latency = 0.0
    if payload.include_audio:
        tts_req = SpeakRequest(
            text=answer_text[:2500],
            language_code=payload.language_code,
            output_audio_codec="wav",
        )
        tts_key = store.cost_saver.hash_key("bulbul", tts_req.model_dump())
        cached_tts = store.cost_saver.get(tts_key)
        if cached_tts is not None:
            audio_b64 = cached_tts.audio_base64
            store.cost_saver.record_cache_hit("bulbul", len(answer_text))
        else:
            tts_res = await tts.synthesize(tts_req)
            tts_latency = tts_res.latency_ms
            if not tts_res.fallback_used and tts_res.audio_base64:
                audio_b64 = tts_res.audio_base64
                store.cost_saver.record_live_call("bulbul")
                store.cost_saver.set(tts_key, tts_res)
            else:
                tts_fallback = True
                store.cost_saver.record_failure("bulbul")

    store.add_audit_event(
        factory_id=fid,
        actor=user,
        event_type="COPILOT_QUERY",
        entity_type="copilot",
        entity_id=tool_used,
        payload={"intent": intent, "language": payload.language_code, "fallback": llm_fallback},
    )

    return CopilotResponse(
        query=payload.query,
        intent=intent,
        tool_used=tool_used,
        language_code=payload.language_code,
        answer_text=answer_text,
        data=data,
        sources=sources,
        llm_model=llm_model,
        llm_fallback_used=llm_fallback,
        llm_latency_ms=llm_latency,
        audio_base64=audio_b64,
        tts_fallback_used=tts_fallback,
        tts_latency_ms=tts_latency,
    )
