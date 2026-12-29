"""Services for Recovery, Quality Holds, Unified Ops, Knowledge & Operator Warnings."""

import uuid
from collections import Counter

from app.core.config import Settings
from app.integrations.sarvam import EmbeddingGemmaService, SarvamLLMService
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, utc_now
from app.schemas.manufacturing_intel import FactoryMemoryRequest
from app.schemas.ops_recovery import (
    KnowledgeInvestigateRequest,
    KnowledgeInvestigateResponse,
    MachineOpsStatus,
    OperationalWarningsResponse,
    ProductionRecoveryRecord,
    QualityHoldRecord,
    UnifiedOpsReport,
)
from app.services.factory_memory import search_factory_memory
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES


def recompute_recovery(
    store: InMemoryFactoryStore, rec: ProductionRecoveryRecord
) -> ProductionRecoveryRecord:
    """Recompute repair duration, post-repair recovery delay, and total recovery time."""
    wo = store.work_orders.get(rec.work_order_id)
    breakdown_at = wo.created_at if wo else rec.breakdown_reported_at
    repair_done_at = (
        (wo.completed_at or wo.closed_at)
        if wo and (wo.completed_at or wo.closed_at)
        else rec.repair_completed_at
    )
    open_blockers = sum(1 for b in rec.blockers if b.status == "OPEN")

    repair_min = (
        round(max(0.0, (repair_done_at - breakdown_at).total_seconds() / 60.0), 2)
        if repair_done_at
        else None
    )
    post_delay_min = (
        round(max(0.0, (rec.production_resumed_at - repair_done_at).total_seconds() / 60.0), 2)
        if repair_done_at and rec.production_resumed_at
        else None
    )
    total_min = (
        round(max(0.0, (rec.production_resumed_at - breakdown_at).total_seconds() / 60.0), 2)
        if rec.production_resumed_at
        else None
    )

    if rec.production_resumed_at is not None:
        new_status = "PRODUCTION_RESUMED"
    elif repair_done_at is not None:
        new_status = "BLOCKED_AFTER_REPAIR"
    else:
        new_status = "AWAITING_REPAIR"

    return rec.model_copy(
        update={
            "breakdown_reported_at": breakdown_at,
            "repair_completed_at": repair_done_at,
            "repair_duration_minutes": repair_min,
            "post_repair_recovery_delay_minutes": post_delay_min,
            "total_breakdown_to_recovery_minutes": total_min,
            "open_blocker_count": open_blockers,
            "status": new_status,
            "updated_at": utc_now(),
        }
    )


def recompute_quality_hold(hold: QualityHoldRecord) -> QualityHoldRecord:
    """Compute missing documentation and readiness state deterministically."""
    missing = [d.doc_name for d in hold.docs if not d.completed]
    if hold.status == "RELEASED":
        new_status = "RELEASED"
    elif not missing:
        new_status = "READY_FOR_RELEASE"
    else:
        new_status = "HOLD"
    return hold.model_copy(
        update={
            "missing_docs": missing,
            "status": new_status,
            "updated_at": utc_now(),
        }
    )


def build_unified_ops_report(
    store: InMemoryFactoryStore,
    factory_id: str,
    *,
    planned_minutes_per_machine: float = 480.0,
) -> UnifiedOpsReport:
    """Connect maintenance, recovery blockers, quality holds, and planned vs actual time."""
    wos = [wo for wo in store.work_orders.values() if wo.factory_id == factory_id]
    recs = [
        recompute_recovery(store, r)
        for r in store.recovery_records.values()
        if r.factory_id == factory_id
    ]
    holds = [
        h for h in store.quality_holds.values() if h.factory_id == factory_id
    ]
    obs = [
        o for o in store.observations.values() if o.factory_id == factory_id
    ]

    machine_rows: list[MachineOpsStatus] = []
    evidence: list[str] = []

    for m in store.machines.values():
        if m.factory_id != factory_id:
            continue
        m_wos = [w for w in wos if w.machine_id == m.id]
        open_wos = [w for w in m_wos if w.status in OPEN_WORK_ORDER_STATUSES]
        m_recs = [r for r in recs if r.machine_id == m.id]
        active_blockers = sum(
            r.open_blocker_count for r in m_recs if r.status != "PRODUCTION_RESUMED"
        )
        m_job_codes = {
            j.job_code.upper()
            for j in store.production_jobs.values()
            if j.factory_id == factory_id and j.machine_id == m.id
        }
        active_holds = sum(
            1 for h in holds if h.status != "RELEASED" and h.job_code.upper() in m_job_codes
        )

        # Prefer total_breakdown_to_recovery when tracked; otherwise measured WO downtime.
        rec_wo_ids = {r.work_order_id for r in m_recs}
        dt_minutes = 0.0
        for r in m_recs:
            dt_minutes += r.total_breakdown_to_recovery_minutes or r.repair_duration_minutes or 0.0
        for w in m_wos:
            if w.id in rec_wo_ids:
                continue
            dt_minutes += store.compute_downtime(w).total_downtime_minutes or 0.0
        dt_minutes = round(dt_minutes, 2)

        actual_avail = round(max(0.0, planned_minutes_per_machine - dt_minutes), 2)
        avail_pct = (
            round((actual_avail / planned_minutes_per_machine) * 100.0, 1)
            if planned_minutes_per_machine > 0
            else None
        )

        if open_wos:
            av_status = "DOWN_MAINTENANCE"
        elif any(r.status == "BLOCKED_AFTER_REPAIR" for r in m_recs):
            av_status = "BLOCKED_RECOVERY"
        else:
            av_status = "RUNNING"

        ev_ids = [w.id for w in open_wos[:3]] + [r.id for r in m_recs[:2]]
        machine_rows.append(
            MachineOpsStatus(
                machine_id=m.id,
                machine_code=m.machine_code,
                name=m.name,
                operational_status=m.status,
                availability_status=av_status,  # type: ignore[arg-type]
                open_work_orders=len(open_wos),
                active_recovery_blockers=active_blockers,
                active_quality_holds=active_holds,
                planned_minutes=planned_minutes_per_machine,
                measured_downtime_minutes=dt_minutes,
                actual_available_minutes=actual_avail,
                availability_percent=avail_pct,
                evidence_ids=ev_ids,
            )
        )

    cat_counts: Counter[str] = Counter()
    for w in wos:
        if w.prism_classification:
            cat_counts[w.prism_classification.incident_type.choice] += 1
        else:
            cat_counts["unclassified"] += 1

    recurring_cats = [
        {"category": cat, "count": cnt} for cat, cnt in cat_counts.most_common()
    ]
    post_delays = [
        r.post_repair_recovery_delay_minutes
        for r in recs
        if r.post_repair_recovery_delay_minutes is not None
    ]
    avg_delay = round(sum(post_delays) / len(post_delays), 2) if post_delays else None

    total_blockers = sum(
        r.open_blocker_count for r in recs if r.status != "PRODUCTION_RESUMED"
    )
    active_holds_total = sum(1 for h in holds if h.status != "RELEASED")

    evidence.append(f"{len(wos)} work order(s) analyzed across {len(machine_rows)} machine(s).")
    if total_blockers:
        evidence.append(f"{total_blockers} open post-repair production blocker(s) active.")
    if active_holds_total:
        evidence.append(f"{active_holds_total} active quality hold(s) pending docs or release.")
    if obs:
        evidence.append(f"{len(obs)} operator pre-breakdown observation(s) logged.")

    return UnifiedOpsReport(
        factory_id=factory_id,
        planned_minutes_per_machine=planned_minutes_per_machine,
        machines=machine_rows,
        recurring_stoppage_categories=recurring_cats,
        total_open_blockers=total_blockers,
        total_quality_holds_active=active_holds_total,
        total_operator_warnings=len(obs),
        avg_post_repair_delay_minutes=avg_delay,
        evidence_summary=evidence,
        note=(
            "Planned vs. actual availability uses owner-provided planned minutes minus "
            "measured recovery/downtime records. Zero fabricated metrics."
        ),
    )


async def run_knowledge_investigation(
    *,
    store: InMemoryFactoryStore,
    user: UserRecord,
    payload: KnowledgeInvestigateRequest,
    embedder: EmbeddingGemmaService,
    llm: SarvamLLMService,
    settings: Settings,
) -> KnowledgeInvestigateResponse:
    """Investigate a symptom using historical incidents, repair notes, manuals & citations."""
    mem = await search_factory_memory(
        store=store,
        user=user,
        payload=FactoryMemoryRequest(
            question=payload.symptom_query,
            machine_id=payload.machine_id,
            top_k=payload.top_k,
        ),
        embedder=embedder,
        settings=settings,
    )
    machine = (
        store.get_machine(user.factory_id, payload.machine_id)
        if payload.machine_id
        else None
    )
    m_code = machine.machine_code if machine else None

    q_tokens = {tok for tok in payload.symptom_query.lower().split() if len(tok) >= 4}
    repeat_cnt = 0
    for wo in store.work_orders.values():
        if wo.factory_id != user.factory_id:
            continue
        if payload.machine_id and wo.machine_id != payload.machine_id:
            continue
        text = " ".join(
            [wo.transcript_corrected or wo.original_report_text, *wo.reported_symptoms]
        ).lower()
        if any(tok in text for tok in q_tokens):
            repeat_cnt += 1

    corrective_actions = [
        f"{h.source_id}: {h.resolution_summary}"
        for h in mem.hits
        if h.resolution_summary
    ]
    manual_refs = [
        f"{h.title} ({h.source_id})"
        for h in mem.hits
        if h.source_type == "manual"
    ]
    evidence_ids = [h.source_id for h in mem.hits]

    fallback_used = False
    model_used = "deterministic-fallback"
    summary = (
        f"Found {len(mem.hits)} related item(s) ({repeat_cnt} matching breakdown(s)). "
        f"Previous corrective actions: {len(corrective_actions)}. "
        f"Manual references: {len(manual_refs)}. "
        + (f"Evidence: {', '.join(evidence_ids[:5])}." if evidence_ids else "")
    )
    if settings.sarvam_configured and mem.hits:
        try:
            snap = {
                "symptom_query": payload.symptom_query,
                "machine_code": m_code,
                "repeated_failure_count": repeat_cnt,
                "previous_corrective_actions": corrective_actions[:4],
                "manual_references": manual_refs[:3],
                "evidence_ids": evidence_ids[:5],
            }
            text, _req_id, _lat = await llm.generate_ops_insight(
                pillar="knowledge investigation with source references",
                stats_snapshot=snap,
                language_code=payload.language_code,
            )
            summary = text
            model_used = settings.sarvam_llm_conversations_model
            store.cost_saver.record_live_call("sarvam-105b")
        except SarvamError:
            fallback_used = True
            store.cost_saver.record_failure("sarvam-105b")
    else:
        fallback_used = True

    return KnowledgeInvestigateResponse(
        symptom_query=payload.symptom_query,
        machine_code=m_code,
        repeated_failure_count=repeat_cnt,
        previous_corrective_actions=corrective_actions,
        manual_references=manual_refs,
        evidence_ids=evidence_ids,
        hits=[h.model_dump() for h in mem.hits],
        investigation_summary=summary,
        llm_model=model_used,
        fallback_used=fallback_used,
        note=(
            "Investigation summary cites only retrieved factory records and manuals. "
            "Verify technical steps with a qualified maintenance supervisor."
        ),
    )


def build_operational_warnings(
    store: InMemoryFactoryStore, factory_id: str
) -> OperationalWarningsResponse:
    """List pre-breakdown operator observations and flag repeated warning patterns."""
    obs = sorted(
        (o for o in store.observations.values() if o.factory_id == factory_id),
        key=lambda o: o.observed_at,
        reverse=True,
    )
    alerts: list[str] = []
    seen_alert_keys: set[tuple[str, str]] = set()
    for o in obs:
        if o.pattern_alert and (o.machine_code, o.observation_type) not in seen_alert_keys:
            seen_alert_keys.add((o.machine_code, o.observation_type))
            alerts.append(
                f"{o.machine_code}: {o.pattern_count_on_machine} {o.observation_type} "
                "observation(s) logged — consider human inspection."
            )
    return OperationalWarningsResponse(
        factory_id=factory_id,
        total_observations=len(obs),
        pattern_alerts=alerts,
        observations=obs,
    )


def new_blocker_id() -> str:
    return f"BLK-{uuid.uuid4().hex[:6].upper()}"
