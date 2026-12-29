"""API router for Production Recovery, Quality Holds, Unified Ops, Knowledge & Warnings."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.ai import get_llm_service
from app.api.deps import get_current_user, require_roles
from app.api.intelligence import get_embedding_service
from app.core.config import Settings, get_settings
from app.core.rate_limit import limit_ai_requests
from app.integrations.sarvam import EmbeddingGemmaService, SarvamLLMService
from app.repositories.in_memory import (
    InMemoryFactoryStore,
    UserRecord,
    WorkOrderRecord,
    get_store,
    utc_now,
)
from app.schemas.ai import OperatingStatus, ProposedPriority
from app.schemas.domain import (
    ExtractionStatus,
    InputMode,
    StatusHistoryEntry,
    UserRole,
    WorkOrderPublic,
    WorkOrderStatus,
)
from app.schemas.ops_recovery import (
    KnowledgeInvestigateRequest,
    KnowledgeInvestigateResponse,
    OperationalWarningsResponse,
    OperatorObservationCreate,
    OperatorObservationRecord,
    ProductionRecoveryCreate,
    ProductionRecoveryRecord,
    ProductionRecoveryResumeRequest,
    QualityDocItem,
    QualityHoldCreate,
    QualityHoldRecord,
    QualityHoldUpdate,
    QualityReleaseRequest,
    RecoveryBlocker,
    RecoveryBlockerCreate,
    RecoveryBlockerUpdate,
    UnifiedOpsReport,
)
from app.services.ops_recovery import (
    build_operational_warnings,
    build_unified_ops_report,
    new_blocker_id,
    recompute_quality_hold,
    recompute_recovery,
    run_knowledge_investigation,
)

router = APIRouter(prefix="/ops-recovery", tags=["recovery-quality-intelligence"])

_MGMT_ROLES = (UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN)


def _validate_quality_qtys(
    inspected: int, accepted: int, rework: int, rejected: int
) -> None:
    total = accepted + rework + rejected
    if inspected > 0 and total > inspected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"accepted ({accepted}) + rework ({rework}) + rejected ({rejected}) "
                f"= {total} exceeds inspected_qty ({inspected})."
            ),
        )


# ---- 1. Production Recovery Coordinator (Priority 1) ----


@router.get("/recovery", response_model=list[ProductionRecoveryRecord])
def list_recovery_records(
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> list[ProductionRecoveryRecord]:
    rows = [
        recompute_recovery(store, r)
        for r in store.recovery_records.values()
        if r.factory_id == user.factory_id
    ]
    for r in rows:
        store.recovery_records[r.id] = r
    rows.sort(key=lambda r: r.created_at, reverse=True)
    return rows


@router.post("/recovery", response_model=ProductionRecoveryRecord, status_code=201)
def create_recovery_record(
    payload: ProductionRecoveryCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> ProductionRecoveryRecord:
    wo = store.work_orders.get(payload.work_order_id)
    if wo is None or wo.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Work order not found in this factory.")
    machine = store.machines.get(wo.machine_id) if wo.machine_id else None
    now = utc_now()
    blockers = [
        RecoveryBlocker(
            id=new_blocker_id(),
            category=b.category,
            description=b.description.strip(),
            owner_name=b.owner_name.strip(),
            owner_role=b.owner_role.strip(),
            created_at=now,
        )
        for b in payload.initial_blockers
    ]
    rec = ProductionRecoveryRecord(
        id=f"RCV-{uuid.uuid4().hex[:6].upper()}",
        factory_id=user.factory_id,
        work_order_id=wo.id,
        machine_id=wo.machine_id,
        machine_code=machine.machine_code if machine else None,
        affected_job_codes=[c.strip().upper() for c in payload.affected_job_codes if c.strip()],
        status="AWAITING_REPAIR",
        breakdown_reported_at=wo.created_at,
        blockers=blockers,
        notes=payload.notes.strip(),
        created_at=now,
        updated_at=now,
    )
    computed = recompute_recovery(store, rec)
    store.recovery_records[computed.id] = computed
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="RECOVERY_TRACKER_CREATED",
        entity_type="recovery",
        entity_id=computed.id,
        payload={"work_order_id": wo.id, "jobs": computed.affected_job_codes},
    )
    return computed


@router.post("/recovery/{recovery_id}/blockers", response_model=ProductionRecoveryRecord)
def add_recovery_blocker(
    recovery_id: str,
    payload: RecoveryBlockerCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> ProductionRecoveryRecord:
    rec = store.recovery_records.get(recovery_id)
    if rec is None or rec.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Recovery record not found.")
    blocker = RecoveryBlocker(
        id=new_blocker_id(),
        category=payload.category,
        description=payload.description.strip(),
        owner_name=payload.owner_name.strip(),
        owner_role=payload.owner_role.strip(),
        created_at=utc_now(),
    )
    updated = recompute_recovery(
        store, rec.model_copy(update={"blockers": [*rec.blockers, blocker]})
    )
    store.recovery_records[recovery_id] = updated
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="RECOVERY_BLOCKER_ADDED",
        entity_type="recovery",
        entity_id=recovery_id,
        payload={"blocker_id": blocker.id, "category": blocker.category},
    )
    return updated


@router.patch(
    "/recovery/{recovery_id}/blockers/{blocker_id}",
    response_model=ProductionRecoveryRecord,
)
def update_recovery_blocker(
    recovery_id: str,
    blocker_id: str,
    payload: RecoveryBlockerUpdate,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> ProductionRecoveryRecord:
    rec = store.recovery_records.get(recovery_id)
    if rec is None or rec.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Recovery record not found.")
    found = False
    new_blockers: list[RecoveryBlocker] = []
    for b in rec.blockers:
        if b.id == blocker_id:
            found = True
            new_blockers.append(
                b.model_copy(
                    update={
                        "status": payload.status,
                        "resolution_note": payload.resolution_note.strip(),
                        "resolved_at": utc_now() if payload.status == "RESOLVED" else None,
                    }
                )
            )
        else:
            new_blockers.append(b)
    if not found:
        raise HTTPException(status_code=404, detail="Blocker not found.")
    updated = recompute_recovery(store, rec.model_copy(update={"blockers": new_blockers}))
    store.recovery_records[recovery_id] = updated
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="RECOVERY_BLOCKER_UPDATED",
        entity_type="recovery",
        entity_id=recovery_id,
        payload={"blocker_id": blocker_id, "status": payload.status},
    )
    return updated


@router.post("/recovery/{recovery_id}/resume", response_model=ProductionRecoveryRecord)
def mark_production_resumed(
    recovery_id: str,
    payload: ProductionRecoveryResumeRequest,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> ProductionRecoveryRecord:
    rec = store.recovery_records.get(recovery_id)
    if rec is None or rec.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Recovery record not found.")
    rec = recompute_recovery(store, rec)
    if rec.open_blocker_count > 0 and not payload.force_resume_with_open_blockers:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"{rec.open_blocker_count} production blocker(s) are still OPEN. "
                "Resolve them before resuming production (or confirm override)."
            ),
        )
    notes = f"{rec.notes} | Resumed: {payload.notes}".strip(" |") if payload.notes else rec.notes
    updated = recompute_recovery(
        store,
        rec.model_copy(update={"production_resumed_at": utc_now(), "notes": notes}),
    )
    store.recovery_records[recovery_id] = updated
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="PRODUCTION_RESUMED",
        entity_type="recovery",
        entity_id=recovery_id,
        payload={
            "repair_minutes": updated.repair_duration_minutes,
            "post_repair_delay_minutes": updated.post_repair_recovery_delay_minutes,
            "total_minutes": updated.total_breakdown_to_recovery_minutes,
        },
    )
    return updated


# ---- 2. Quality Hold & Release Intelligence ----


@router.get("/quality-holds", response_model=list[QualityHoldRecord])
def list_quality_holds(
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> list[QualityHoldRecord]:
    holds = [h for h in store.quality_holds.values() if h.factory_id == user.factory_id]
    holds.sort(key=lambda h: h.created_at, reverse=True)
    return holds


@router.post("/quality-holds", response_model=QualityHoldRecord, status_code=201)
def create_quality_hold(
    payload: QualityHoldCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> QualityHoldRecord:
    _validate_quality_qtys(
        payload.inspected_qty, payload.accepted_qty, payload.rework_qty, payload.rejected_qty
    )
    now = utc_now()
    docs = [QualityDocItem(doc_name=d.strip()) for d in payload.required_docs if d.strip()]
    hold = recompute_quality_hold(
        QualityHoldRecord(
            id=f"QH-{uuid.uuid4().hex[:6].upper()}",
            factory_id=user.factory_id,
            job_code=payload.job_code.strip().upper(),
            product_name=payload.product_name.strip(),
            hold_reason=payload.hold_reason.strip(),
            inspected_qty=payload.inspected_qty,
            accepted_qty=payload.accepted_qty,
            rework_qty=payload.rework_qty,
            rejected_qty=payload.rejected_qty,
            docs=docs,
            measurements=list(payload.measurements),
            held_by=user.full_name,
            created_at=now,
            updated_at=now,
        )
    )
    store.quality_holds[hold.id] = hold
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="QUALITY_HOLD_CREATED",
        entity_type="quality_hold",
        entity_id=hold.id,
        payload={"job_code": hold.job_code, "missing_docs": hold.missing_docs},
    )
    return hold


@router.patch("/quality-holds/{hold_id}", response_model=QualityHoldRecord)
def update_quality_hold(
    hold_id: str,
    payload: QualityHoldUpdate,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> QualityHoldRecord:
    hold = store.quality_holds.get(hold_id)
    if hold is None or hold.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Quality hold not found.")
    if hold.status == "RELEASED":
        raise HTTPException(status_code=409, detail="Released quality hold is immutable.")
    updates = payload.model_dump(exclude_unset=True)
    if payload.docs is not None:
        updates["docs"] = list(payload.docs)
    if payload.measurements is not None:
        updates["measurements"] = list(payload.measurements)
    merged = hold.model_copy(update=updates)
    _validate_quality_qtys(
        merged.inspected_qty, merged.accepted_qty, merged.rework_qty, merged.rejected_qty
    )
    updated = recompute_quality_hold(merged)
    store.quality_holds[hold_id] = updated
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="QUALITY_HOLD_UPDATED",
        entity_type="quality_hold",
        entity_id=hold_id,
        payload={"status": updated.status, "missing_docs": updated.missing_docs},
    )
    return updated


@router.post("/quality-holds/{hold_id}/release", response_model=QualityHoldRecord)
def release_quality_hold(
    hold_id: str,
    payload: QualityReleaseRequest,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> QualityHoldRecord:
    hold = store.quality_holds.get(hold_id)
    if hold is None or hold.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Quality hold not found.")
    hold = recompute_quality_hold(hold)
    if hold.status == "RELEASED":
        raise HTTPException(status_code=409, detail="Quality hold already released.")
    if hold.missing_docs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot release batch with incomplete documentation: "
                + ", ".join(hold.missing_docs)
            ),
        )
    released = hold.model_copy(
        update={
            "status": "RELEASED",
            "released_by": user.full_name,
            "release_notes": payload.release_notes.strip(),
            "released_at": utc_now(),
            "updated_at": utc_now(),
        }
    )
    store.quality_holds[hold_id] = released
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="QUALITY_HOLD_RELEASED",
        entity_type="quality_hold",
        entity_id=hold_id,
        payload={"job_code": released.job_code, "accepted_qty": released.accepted_qty},
    )
    return released


# ---- 3. Unified Factory Operations Intelligence ----


@router.get("/unified-report", response_model=UnifiedOpsReport)
def get_unified_ops_report(
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    planned_minutes_per_machine: Annotated[float, Query(gt=0, le=43200)] = 480.0,
) -> UnifiedOpsReport:
    return build_unified_ops_report(
        store,
        user.factory_id,
        planned_minutes_per_machine=planned_minutes_per_machine,
    )


# ---- 4. Factory Knowledge Intelligence ----


@router.post(
    "/knowledge-investigate",
    response_model=KnowledgeInvestigateResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def investigate_knowledge(
    payload: KnowledgeInvestigateRequest,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    embedder: Annotated[EmbeddingGemmaService, Depends(get_embedding_service)],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeInvestigateResponse:
    return await run_knowledge_investigation(
        store=store,
        user=user,
        payload=payload,
        embedder=embedder,
        llm=llm,
        settings=settings,
    )


# ---- 5. Operational Warning Intelligence (Pre-Breakdown Voice/Text Observations) ----


@router.get("/observations", response_model=OperationalWarningsResponse)
def list_observations(
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> OperationalWarningsResponse:
    return build_operational_warnings(store, user.factory_id)


@router.post("/observations", response_model=OperatorObservationRecord, status_code=201)
def create_observation(
    payload: OperatorObservationCreate,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> OperatorObservationRecord:
    machine = store.get_machine(user.factory_id, payload.machine_id)
    if machine is None:
        raise HTTPException(status_code=400, detail="Unknown machine_id for this factory.")

    prior_same = sum(
        1
        for o in store.observations.values()
        if o.factory_id == user.factory_id
        and o.machine_id == machine.id
        and o.observation_type == payload.observation_type
    )
    pattern_count = prior_same + 1

    # Compare against historical work orders on the same machine via keyword overlap.
    tokens = {t for t in payload.symptom_text.lower().split() if len(t) >= 4}
    related_wos: list[str] = []
    for wo in store.work_orders.values():
        if wo.factory_id != user.factory_id or wo.machine_id != machine.id:
            continue
        haystack = " ".join(
            [wo.transcript_corrected or wo.original_report_text, *wo.reported_symptoms]
        ).lower()
        if any(tok in haystack for tok in tokens) or payload.observation_type.lower() in haystack:
            related_wos.append(wo.id)

    obs = OperatorObservationRecord(
        id=f"OBS-{uuid.uuid4().hex[:6].upper()}",
        factory_id=user.factory_id,
        machine_id=machine.id,
        machine_code=machine.machine_code,
        reporter_id=user.id,
        reporter_name=user.full_name,
        observation_type=payload.observation_type,
        symptom_text=payload.symptom_text.strip(),
        input_mode=payload.input_mode,
        language_code=payload.language_code,
        perceived_severity=payload.perceived_severity,
        pattern_count_on_machine=pattern_count,
        pattern_alert=pattern_count >= 2,
        related_historical_wo_ids=related_wos[:5],
        observed_at=utc_now(),
    )
    store.observations[obs.id] = obs
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="OPERATOR_OBSERVATION_LOGGED",
        entity_type="observation",
        entity_id=obs.id,
        payload={
            "machine_code": machine.machine_code,
            "type": obs.observation_type,
            "pattern_alert": obs.pattern_alert,
        },
    )
    return obs


@router.post("/observations/{obs_id}/create-inspection", response_model=WorkOrderPublic)
def convert_observation_to_inspection(
    obs_id: str,
    user: Annotated[UserRecord, Depends(require_roles(*_MGMT_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    obs = store.observations.get(obs_id)
    if obs is None or obs.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Observation not found.")
    if obs.linked_work_order_id and obs.linked_work_order_id in store.work_orders:
        return store.to_work_order_public(store.work_orders[obs.linked_work_order_id])

    now = utc_now()
    wo_id = f"WO-{uuid.uuid4().hex[:8].upper()}"
    wo = WorkOrderRecord(
        id=wo_id,
        factory_id=user.factory_id,
        machine_id=obs.machine_id,
        reporter_id=user.id,
        idempotency_key=f"obs-insp-{obs.id}",
        status=WorkOrderStatus.PENDING_APPROVAL,
        input_mode=InputMode(obs.input_mode),
        original_report_text=(
            f"[Inspection Request from {obs.id}] "
            f"{obs.observation_type}: {obs.symptom_text}"
        ),
        original_language=obs.language_code,
        transcript_raw=obs.symptom_text if obs.input_mode == "VOICE" else None,
        transcript_corrected=None,
        reported_symptoms=[obs.observation_type.lower(), obs.symptom_text[:80]],
        reported_operating_status=OperatingStatus.RUNNING_DEGRADED,
        proposed_priority=(
            ProposedPriority.HIGH if obs.perceived_severity == "HIGH" else ProposedPriority.MEDIUM
        ),
        extraction_status=ExtractionStatus.NOT_RUN,
        created_at=now,
        updated_at=now,
        status_history=[
            StatusHistoryEntry(
                previous_status=None,
                new_status=WorkOrderStatus.PENDING_APPROVAL,
                actor_id=user.id,
                actor_name=user.full_name,
                actor_role=user.role,
                reason=f"Inspection request created from warning observation {obs.id}",
                timestamp=now,
            )
        ],
    )
    store.work_orders[wo_id] = wo
    store.idempotency_index[(user.factory_id, wo.idempotency_key)] = wo_id
    store.observations[obs_id] = obs.model_copy(update={"linked_work_order_id": wo_id})
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="INSPECTION_REQUEST_FROM_OBSERVATION",
        entity_type="work_order",
        entity_id=wo_id,
        payload={"observation_id": obs_id, "machine_code": obs.machine_code},
    )
    return store.to_work_order_public(wo)
