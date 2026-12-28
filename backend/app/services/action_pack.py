"""Action Dispatch Pack: turns live factory state into human-reviewed multilingual messages.

Generates 3 copy-ready operational drafts grounded strictly in verified factory records:
1. Vendor Emergency RFQ (WhatsApp / Email)
2. Customer Delay Proactive Heads-Up
3. Shift-to-Shift Handover Card (with optional Bulbul spoken voice note)

Never fabricates prices, promises delivery dates, or auto-sends external messages.
"""

from app.core.config import Settings
from app.integrations.sarvam import BulbulTTSService, MayuraTranslateService
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore
from app.schemas.ai import SpeakRequest
from app.schemas.intelligence import TranslateRequest
from app.schemas.manufacturing_intel import (
    ActionPackRequest,
    ActionPackResponse,
    DispatchMessage,
)
from app.schemas.operations_intel import StockHealth
from app.services.early_warnings import build_early_warnings
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES


async def _maybe_translate(
    *,
    text: str,
    target_lang: str,
    translator: MayuraTranslateService,
    store: InMemoryFactoryStore,
    settings: Settings,
    use_translation: bool,
) -> tuple[str, str]:
    if target_lang == "en-IN" or not use_translation or not settings.sarvam_configured:
        return text, "template-en" if target_lang == "en-IN" else "english-fallback"
    clipped = text[:1000]
    req = TranslateRequest(
        text=clipped,
        source_language_code="en-IN",
        target_language_code=target_lang,  # type: ignore[arg-type]
        mode="modern-colloquial",
    )
    cache_key = store.cost_saver.hash_key("mayura", req.model_dump())
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        store.cost_saver.record_cache_hit("mayura", len(clipped))
        return str(cached.translated_text), f"{settings.sarvam_translate_model} (cached)"
    try:
        res = await translator.translate(req)
        store.cost_saver.record_live_call("mayura")
        store.cost_saver.set(cache_key, res)
        return res.translated_text, settings.sarvam_translate_model
    except SarvamError:
        store.cost_saver.record_failure("mayura")
        return text, "english-fallback"


async def build_action_pack(
    *,
    store: InMemoryFactoryStore,
    factory_id: str,
    payload: ActionPackRequest,
    translator: MayuraTranslateService,
    tts: BulbulTTSService,
    settings: Settings,
) -> ActionPackResponse:
    """Build 3 copy-ready draft dispatches strictly from factory-scoped records."""
    m_filter = payload.machine_code.strip().upper() if payload.machine_code else None
    open_wos = [
        wo
        for wo in store.work_orders.values()
        if wo.factory_id == factory_id and wo.status in OPEN_WORK_ORDER_STATUSES
    ]
    if m_filter:
        open_wos = [
            wo
            for wo in open_wos
            if wo.machine_id
            and (m := store.machines.get(wo.machine_id)) is not None
            and m.machine_code.upper() == m_filter
        ]

    short_items = [
        i
        for i in store.inventory_items.values()
        if i.factory_id == factory_id
        and i.stock_health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON)
    ]
    jobs = [
        j
        for j in store.production_jobs.values()
        if j.factory_id == factory_id
    ]
    ew = build_early_warnings(store, factory_id)

    # --- 1. Vendor Emergency RFQ Draft ---
    if short_items:
        lines = [
            f"- {i.sku} ({i.name}): need {i.recommended_order_qty:g} unit(s) "
            f"[on hand: {i.on_hand_qty:g}, current supplier: {i.supplier_name}]"
            for i in short_items[:5]
        ]
        rfq_en = (
            f"URGENT RFQ ({factory_id}): Please share your best unit price and earliest "
            "delivery lead time for:\n"
            + "\n".join(lines)
            + "\nPlease reply with stock confirmation and dispatch ETA."
        )
        rfq_refs = [i.sku for i in short_items[:5]]
    else:
        rfq_en = (
            f"RFQ Status ({factory_id}): No spare-part shortages currently flagged in inventory. "
            "Update on-hand quantities before sending an emergency RFQ."
        )
        rfq_refs = []

    rfq_body, rfq_by = await _maybe_translate(
        text=rfq_en,
        target_lang=payload.language_code,
        translator=translator,
        store=store,
        settings=settings,
        use_translation=payload.use_translation,
    )

    # --- 2. Customer Delay Proactive Heads-Up ---
    at_risk_jobs = []
    short_sku_set = {i.sku.upper() for i in short_items}
    down_machine_ids = {wo.machine_id for wo in open_wos if wo.machine_id}
    for j in jobs:
        if (j.machine_id and j.machine_id in down_machine_ids) or any(
            sku.upper() in short_sku_set for sku in j.required_skus
        ):
            at_risk_jobs.append(j)

    if at_risk_jobs:
        first = at_risk_jobs[0]
        cust_en = (
            f"Order Update ({first.job_code} - {first.product_name}, {first.target_qty} pcs, "
            f"scheduled {first.due_date}): We are currently coordinating maintenance and "
            "material replenishment on the line. Our team will confirm the exact dispatch "
            "schedule shortly after verification."
        )
        cust_refs = [j.job_code for j in at_risk_jobs[:5]]
    else:
        cust_en = (
            f"Customer Update ({factory_id}): No production orders are currently flagged at risk "
            "of delay. No proactive delay notice is required."
        )
        cust_refs = []

    cust_body, cust_by = await _maybe_translate(
        text=cust_en,
        target_lang=payload.language_code,
        translator=translator,
        store=store,
        settings=settings,
        use_translation=payload.use_translation,
    )

    # --- 3. Shift-to-Shift Handover Card ---
    wo_parts: list[str] = []
    for wo in open_wos[:5]:
        m = store.machines.get(wo.machine_id) if wo.machine_id else None
        m_code = m.machine_code if m else "TBD"
        wo_parts.append(f"{wo.id} ({m_code}: {wo.status.value})")
    wo_summary = ", ".join(wo_parts) if wo_parts else "none"
    flagged_txt = ", ".join(ew.machines_flagged[:5]) if ew.machines_flagged else "none"
    short_txt = ", ".join(i.sku for i in short_items[:5]) if short_items else "none"
    handover_en = (
        f"Shift Handover ({factory_id}): Open work orders ({len(open_wos)}): {wo_summary}. "
        f"Low/critical spares: {short_txt}. "
        f"Recurring warning machines: {flagged_txt}. "
        "Please verify machine status with the supervisor before starting work."
    )
    handover_refs = [wo.id for wo in open_wos[:5]] + [i.sku for i in short_items[:5]]

    handover_body, handover_by = await _maybe_translate(
        text=handover_en,
        target_lang=payload.language_code,
        translator=translator,
        store=store,
        settings=settings,
        use_translation=payload.use_translation,
    )

    # Optional Bulbul voice note for incoming shift handover
    audio_b64: str | None = None
    tts_fallback = False
    if payload.include_audio:
        tts_req = SpeakRequest(
            text=handover_body[:2500],
            language_code=payload.language_code,
            output_audio_codec="wav",
        )
        tts_key = store.cost_saver.hash_key("bulbul", tts_req.model_dump())
        cached_tts = store.cost_saver.get(tts_key)
        if cached_tts is not None:
            audio_b64 = cached_tts.audio_base64
            store.cost_saver.record_cache_hit("bulbul", len(handover_body))
        else:
            tts_res = await tts.synthesize(tts_req)
            if not tts_res.fallback_used and tts_res.audio_base64:
                audio_b64 = tts_res.audio_base64
                store.cost_saver.record_live_call("bulbul")
                store.cost_saver.set(tts_key, tts_res)
            else:
                tts_fallback = True
                store.cost_saver.record_failure("bulbul")

    return ActionPackResponse(
        factory_id=factory_id,
        machine_filter=m_filter,
        language_code=payload.language_code,
        messages=[
            DispatchMessage(
                kind="vendor_rfq",
                title="Vendor Emergency RFQ",
                channel_hint="Copy to WhatsApp / Email supplier",
                language_code=payload.language_code,
                body_text=rfq_body,
                translated_by=rfq_by,
                source_refs=rfq_refs,
            ),
            DispatchMessage(
                kind="customer_delay_notice",
                title="Customer Delay Heads-Up",
                channel_hint="Review & send to customer / planner",
                language_code=payload.language_code,
                body_text=cust_body,
                translated_by=cust_by,
                source_refs=cust_refs,
            ),
            DispatchMessage(
                kind="shift_handover",
                title="Shift-to-Shift Handover Card",
                channel_hint="Share in shift group or play audio",
                language_code=payload.language_code,
                body_text=handover_body,
                translated_by=handover_by,
                source_refs=handover_refs,
            ),
        ],
        audio_base64=audio_b64,
        tts_fallback_used=tts_fallback,
    )
