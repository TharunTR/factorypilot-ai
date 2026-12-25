"""Operational summary, shift handover briefing (105B + Bulbul), CSV export, and audit trail."""

import csv
import io
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.ai import get_llm_service, get_tts_service
from app.api.deps import require_roles
from app.core.config import Settings, get_settings
from app.integrations.sarvam import BulbulTTSService, SarvamLLMService
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store
from app.schemas.ai import SpeakRequest
from app.schemas.domain import (
    AuditEventPublic,
    OperationalSummary,
    ShiftBriefingRequest,
    ShiftBriefingResponse,
    UserRole,
)
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES

router = APIRouter(tags=["analytics"])


def _build_snapshot(
    store: InMemoryFactoryStore, factory_id: str
) -> tuple[OperationalSummary, dict]:
    wos = [wo for wo in store.work_orders.values() if wo.factory_id == factory_id]
    machines = [m for m in store.machines.values() if m.factory_id == factory_id]
    status_counts = Counter(wo.status.value for wo in wos)
    machine_counts = Counter(wo.machine_id for wo in wos if wo.machine_id)

    repeat_machines = []
    for machine_id, count in machine_counts.most_common():
        if count >= 2:
            m = store.machines.get(machine_id)
            repeat_machines.append(
                {
                    "machine_id": machine_id,
                    "machine_code": m.machine_code if m else machine_id,
                    "work_order_count": count,
                }
            )

    total_downtime = 0.0
    total_cost = 0.0
    any_cost_computed = False
    open_count = 0
    for wo in wos:
        if wo.status in OPEN_WORK_ORDER_STATUSES:
            open_count += 1
        metrics = store.compute_downtime(wo)
        if metrics.total_downtime_minutes is not None:
            total_downtime += metrics.total_downtime_minutes
        if metrics.estimated_downtime_cost_inr is not None:
            total_cost += metrics.estimated_downtime_cost_inr
            any_cost_computed = True

    ai_usage = store.cost_saver.summary()
    machines_with_rate = sum(1 for m in machines if m.downtime_cost_per_hour_inr is not None)
    summary = OperationalSummary(
        total_work_orders=len(wos),
        by_status=dict(status_counts),
        duplicate_submissions_prevented=ai_usage.duplicate_submissions_prevented,
        repeat_issue_machines=repeat_machines,
        total_measured_downtime_minutes=round(total_downtime, 2),
        estimated_downtime_cost_inr=round(total_cost, 2) if any_cost_computed else None,
        machines_with_cost_rate=machines_with_rate,
        total_machines=len(machines),
        ai_usage=ai_usage,
        note=(
            "All counts are measured from live session records. INR cost is shown only "
            "for machines with an owner-configured hourly downtime rate."
        ),
    )
    snapshot = {
        "total_work_orders": len(wos),
        "open_work_orders": open_count,
        "pending_approval": status_counts.get("PENDING_APPROVAL", 0),
        "pending_verification": status_counts.get("PENDING_VERIFICATION", 0),
        "closed_work_orders": status_counts.get("CLOSED", 0),
        "duplicate_submissions_prevented": ai_usage.duplicate_submissions_prevented,
        "repeat_issue_machines": [
            f"{rm['machine_code']} ({rm['work_order_count']} WOs)" for rm in repeat_machines
        ],
        "total_measured_downtime_minutes": round(total_downtime, 2),
        "estimated_downtime_cost_inr": round(total_cost, 2) if any_cost_computed else None,
    }
    return summary, snapshot


def _deterministic_briefing(snapshot: dict, language_code: str) -> str:
    cost_part = (
        f"Estimated downtime cost is rupees {snapshot['estimated_downtime_cost_inr']}."
        if snapshot["estimated_downtime_cost_inr"] is not None
        else "Hourly downtime rates are not configured for cost estimation yet."
    )
    repeats = (
        ", ".join(snapshot["repeat_issue_machines"])
        if snapshot["repeat_issue_machines"]
        else "none"
    )
    if language_code == "hi-IN":
        return (
            f"शिफ्ट हैंडओवर सारांश। कुल {snapshot['total_work_orders']} वर्क ऑर्डर में से "
            f"{snapshot['open_work_orders']} खुले हैं और "
            f"{snapshot['pending_approval']} अनुमोदन के लिए लंबित हैं। "
            f"दर्ज किया गया डाउनटाइम {snapshot['total_measured_downtime_minutes']} मिनट है। "
            f"बार-बार खराब होने वाली मशीनें: {repeats}।"
        )
    if language_code == "kn-IN":
        return (
            f"ಶಿಫ್ಟ್ ಹ್ಯಾಂಡ್‌ಓವರ್ ಸಾರಾಂಶ. ಒಟ್ಟು {snapshot['total_work_orders']} ವರ್ಕ್ ಆರ್ಡರ್‌ಗಳಲ್ಲಿ "
            f"{snapshot['open_work_orders']} ತೆರೆದಿವೆ ಮತ್ತು "
            f"{snapshot['pending_approval']} ಅನುಮೋದನೆಗೆ ಬಾಕಿ ಇವೆ. "
            f"ಅಳತೆ ಮಾಡಿದ ಡೌನ್‌ಟೈಮ್ {snapshot['total_measured_downtime_minutes']} ನಿಮಿಷಗಳು. "
            f"ಪುನರಾವರ್ತಿತ ದೋಷ ಯಂತ್ರಗಳು: {repeats}."
        )
    return (
        f"Shift handover summary. Out of {snapshot['total_work_orders']} total work orders, "
        f"{snapshot['open_work_orders']} are open, {snapshot['pending_approval']} await approval, "
        f"and {snapshot['closed_work_orders']} are closed. "
        f"Measured downtime is {snapshot['total_measured_downtime_minutes']} minutes. "
        f"Repeat-issue machines: {repeats}. {cost_part}"
    )


def _csv_safe(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


@router.get("/analytics/summary", response_model=OperationalSummary)
def operational_summary(
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> OperationalSummary:
    summary, _snapshot = _build_snapshot(store, user.factory_id)
    return summary


@router.post("/analytics/shift-briefing", response_model=ShiftBriefingResponse)
async def generate_shift_briefing(
    payload: ShiftBriefingRequest,
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    tts: Annotated[BulbulTTSService, Depends(get_tts_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ShiftBriefingResponse:
    """Generate a concise spoken + text shift handover briefing from real live data."""
    _summary, snapshot = _build_snapshot(store, user.factory_id)

    llm_cache_key = store.cost_saver.hash_key(
        "sarvam-105b", {"kind": "briefing", "lang": payload.language_code, "snap": snapshot}
    )
    summary_text: str | None = store.cost_saver.get(llm_cache_key)
    llm_fallback = False
    llm_cache_hit = False
    llm_latency = 0.0

    if summary_text is not None:
        llm_cache_hit = True
        store.cost_saver.record_cache_hit("sarvam-105b", len(str(snapshot)))
    elif settings.sarvam_configured:
        try:
            summary_text, _req_id, llm_latency = await llm.generate_shift_briefing(
                stats_snapshot=snapshot,
                language_code=payload.language_code,
            )
            store.cost_saver.record_live_call("sarvam-105b")
            store.cost_saver.set(llm_cache_key, summary_text)
        except SarvamError:
            store.cost_saver.record_failure("sarvam-105b")
            llm_fallback = True
            summary_text = _deterministic_briefing(snapshot, payload.language_code)
    else:
        llm_fallback = True
        summary_text = _deterministic_briefing(snapshot, payload.language_code)

    audio_b64: str | None = None
    tts_fallback = False
    tts_cache_hit = False
    tts_latency = 0.0
    if payload.include_audio:
        tts_req = SpeakRequest(
            text=summary_text[:2500],
            language_code=payload.language_code,  # type: ignore[arg-type]
            output_audio_codec="wav",
        )
        tts_cache_key = store.cost_saver.hash_key("bulbul", tts_req.model_dump())
        cached_tts = store.cost_saver.get(tts_cache_key)
        if cached_tts is not None:
            audio_b64 = cached_tts.audio_base64
            tts_cache_hit = True
            store.cost_saver.record_cache_hit("bulbul", len(summary_text))
        else:
            tts_res = await tts.synthesize(tts_req)
            tts_latency = tts_res.latency_ms
            if not tts_res.fallback_used and tts_res.audio_base64:
                audio_b64 = tts_res.audio_base64
                store.cost_saver.record_live_call("bulbul")
                store.cost_saver.set(tts_cache_key, tts_res)
            else:
                tts_fallback = True
                store.cost_saver.record_failure("bulbul")

    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="SHIFT_BRIEFING_GENERATED",
        entity_type="factory",
        entity_id=user.factory_id,
        payload={
            "language_code": payload.language_code,
            "llm_fallback_used": llm_fallback,
            "llm_cache_hit": llm_cache_hit,
            "tts_cache_hit": tts_cache_hit,
        },
    )
    return ShiftBriefingResponse(
        summary_text=summary_text,
        language_code=payload.language_code,
        snapshot=snapshot,
        llm_model=settings.sarvam_llm_model,
        llm_fallback_used=llm_fallback,
        llm_cache_hit=llm_cache_hit,
        llm_latency_ms=llm_latency,
        audio_base64=audio_b64,
        tts_fallback_used=tts_fallback,
        tts_cache_hit=tts_cache_hit,
        tts_latency_ms=tts_latency,
    )


@router.get("/analytics/export-csv")
def export_maintenance_csv(
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    machine_id: Annotated[str | None, Query()] = None,
) -> StreamingResponse:
    """Export audit-ready maintenance history CSV (formula-injection protected)."""
    wos = [wo for wo in store.work_orders.values() if wo.factory_id == user.factory_id]
    if machine_id:
        wos = [wo for wo in wos if wo.machine_id == machine_id]
    wos.sort(key=lambda w: w.created_at, reverse=True)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "work_order_id",
            "machine_code",
            "status",
            "priority",
            "operating_status",
            "input_mode",
            "original_report_text",
            "transcript_raw",
            "transcript_corrected",
            "symptoms",
            "assigned_technician",
            "work_performed_summary",
            "verification_notes",
            "created_at_utc",
            "closed_at_utc",
            "total_downtime_minutes",
            "hourly_rate_inr",
            "estimated_downtime_cost_inr",
        ]
    )
    for wo in wos:
        pub = store.to_work_order_public(wo)
        writer.writerow(
            [
                _csv_safe(pub.id),
                _csv_safe(pub.machine_code or ""),
                _csv_safe(pub.status.value),
                _csv_safe(pub.proposed_priority.value),
                _csv_safe(pub.reported_operating_status.value),
                _csv_safe(pub.input_mode.value),
                _csv_safe(pub.original_report_text),
                _csv_safe(pub.transcript_raw or ""),
                _csv_safe(pub.transcript_corrected or ""),
                _csv_safe("; ".join(pub.reported_symptoms)),
                _csv_safe(pub.assigned_technician_name or ""),
                _csv_safe(pub.work_performed_summary or ""),
                _csv_safe(pub.verification_notes or ""),
                _csv_safe(pub.created_at.isoformat()),
                _csv_safe(pub.closed_at.isoformat() if pub.closed_at else ""),
                _csv_safe(pub.downtime.total_downtime_minutes),
                _csv_safe(pub.downtime.configured_hourly_rate_inr),
                _csv_safe(pub.downtime.estimated_downtime_cost_inr),
            ]
        )

    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="MAINTENANCE_CSV_EXPORTED",
        entity_type="factory",
        entity_id=user.factory_id,
        payload={"machine_id": machine_id, "row_count": len(wos)},
    )
    filename = f"factorypilot-history-{machine_id or 'all'}.csv"
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/audit-events", response_model=list[AuditEventPublic])
def list_audit_events(
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditEventPublic]:
    events = [ev for ev in store.audit_events if ev.factory_id == user.factory_id]
    return list(reversed(events[-limit:]))
