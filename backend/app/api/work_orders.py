"""Breakdown-to-Resolution work-order API with RBAC, state machine, dedup, and AI provenance."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.ai import get_llm_service
from app.api.deps import get_current_user, require_roles
from app.api.intelligence import get_prism_service
from app.core.config import Settings, get_settings
from app.integrations.sarvam import SarvamLLMService, SarvamPrismService
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import (
    InMemoryFactoryStore,
    UserRecord,
    WorkOrderRecord,
    get_store,
    utc_now,
)
from app.schemas.ai import OperatingStatus
from app.schemas.domain import (
    AIProcessingRecord,
    AssignTechnicianRequest,
    CancelWorkOrderRequest,
    ClarificationRequest,
    CompleteWorkOrderRequest,
    ExtractionStatus,
    MaintenanceActivityEntry,
    ProgressUpdateRequest,
    StatusHistoryEntry,
    SubmitWorkOrderRequest,
    SupervisorReviewRequest,
    TranscriptCorrectionRequest,
    UserRole,
    VerifyWorkOrderRequest,
    WorkOrderCreateRequest,
    WorkOrderCreateResponse,
    WorkOrderPublic,
    WorkOrderStatus,
)
from app.services.operations_math import compute_inventory_metrics
from app.workflows.state_machine import InvalidTransitionError, validate_transition

router = APIRouter(prefix="/work-orders", tags=["work-orders"])


def _append_status(
    wo: WorkOrderRecord,
    actor: UserRecord,
    new_status: WorkOrderStatus,
    reason: str,
    *,
    store: InMemoryFactoryStore,
    enforce_transition: bool = True,
) -> None:
    if enforce_transition:
        try:
            validate_transition(wo.status, new_status, actor.role)
        except InvalidTransitionError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    prev = wo.status
    now = utc_now()
    wo.status = new_status
    wo.updated_at = now
    wo.status_history.append(
        StatusHistoryEntry(
            previous_status=prev,
            new_status=new_status,
            actor_id=actor.id,
            actor_name=actor.full_name,
            actor_role=actor.role,
            reason=reason,
            timestamp=now,
        )
    )
    store.add_audit_event(
        factory_id=wo.factory_id,
        actor=actor,
        event_type="WORK_ORDER_STATUS_CHANGED",
        entity_type="work_order",
        entity_id=wo.id,
        payload={"from": prev.value, "to": new_status.value, "reason": reason},
    )


def _get_wo_for_factory(
    store: InMemoryFactoryStore, factory_id: str, work_order_id: str
) -> WorkOrderRecord:
    wo = store.work_orders.get(work_order_id)
    if wo is None or wo.factory_id != factory_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found.")
    return wo


def _compute_missing_fields(wo: WorkOrderRecord) -> list[str]:
    missing: list[str] = []
    if not wo.machine_id:
        missing.append("machine_id")
    if not wo.reported_symptoms:
        missing.append("reported_symptoms")
    if wo.reported_operating_status == OperatingStatus.UNKNOWN:
        missing.append("reported_operating_status")
    return missing


@router.get("", response_model=list[WorkOrderPublic])
def list_work_orders(
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    status_filter: Annotated[WorkOrderStatus | None, Query(alias="status")] = None,
    machine_id: Annotated[str | None, Query()] = None,
) -> list[WorkOrderPublic]:
    items = [wo for wo in store.work_orders.values() if wo.factory_id == user.factory_id]
    if user.role == UserRole.OPERATOR:
        items = [wo for wo in items if wo.reporter_id == user.id]
    elif user.role == UserRole.TECHNICIAN:
        items = [wo for wo in items if wo.assigned_technician_id == user.id]
    if status_filter:
        items = [wo for wo in items if wo.status == status_filter]
    if machine_id:
        items = [wo for wo in items if wo.machine_id == machine_id]
    items.sort(key=lambda w: w.created_at, reverse=True)
    return [store.to_work_order_public(wo) for wo in items]


@router.get("/{work_order_id}", response_model=WorkOrderPublic)
def get_work_order(
    work_order_id: str,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if user.role == UserRole.OPERATOR and wo.reporter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if user.role == UserRole.TECHNICIAN and wo.assigned_technician_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    return store.to_work_order_public(wo)


@router.post("", response_model=WorkOrderCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_work_order(
    payload: WorkOrderCreateRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.OPERATOR))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    prism: Annotated[SarvamPrismService, Depends(get_prism_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkOrderCreateResponse:
    # 1. Idempotency check prevents duplicate dispatch / duplicate tickets on retries.
    idem_key = (user.factory_id, payload.idempotency_key.strip())
    existing_id = store.idempotency_index.get(idem_key)
    if existing_id and existing_id in store.work_orders:
        store.cost_saver.record_duplicate_prevented()
        existing = store.work_orders[existing_id]
        store.add_audit_event(
            factory_id=user.factory_id,
            actor=user,
            event_type="DUPLICATE_SUBMISSION_PREVENTED",
            entity_type="work_order",
            entity_id=existing.id,
            payload={"idempotency_key": payload.idempotency_key},
        )
        return WorkOrderCreateResponse(
            work_order=store.to_work_order_public(existing),
            duplicate_submission_prevented=True,
            open_issue_warning="Returned existing work order (duplicate idempotency key).",
        )

    if payload.machine_id and store.get_machine(user.factory_id, payload.machine_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected machine does not belong to this factory.",
        )

    now = utc_now()
    wo_id = f"WO-{uuid.uuid4().hex[:8].upper()}"
    wo = WorkOrderRecord(
        id=wo_id,
        factory_id=user.factory_id,
        machine_id=payload.machine_id,
        reporter_id=user.id,
        idempotency_key=payload.idempotency_key.strip(),
        status=WorkOrderStatus.DRAFT,
        input_mode=payload.input_mode,
        original_report_text=payload.original_report_text.strip(),
        original_language=payload.original_language,
        transcript_raw=payload.transcript_raw,
        transcript_corrected=None,
        reported_symptoms=[s.strip() for s in payload.reported_symptoms if s.strip()],
        reported_operating_status=payload.reported_operating_status,
        proposed_priority=payload.proposed_priority,
        required_part_skus=[s.strip().upper() for s in payload.required_part_skus if s.strip()],
        extraction_status=ExtractionStatus.NOT_RUN,
        created_at=now,
        updated_at=now,
    )
    wo.status_history.append(
        StatusHistoryEntry(
            previous_status=None,
            new_status=WorkOrderStatus.DRAFT,
            actor_id=user.id,
            actor_name=user.full_name,
            actor_role=user.role,
            reason="Draft breakdown report created",
            timestamp=now,
        )
    )

    # 2. Optional AI extraction with content-hash cache (falls back cleanly to manual mode).
    if payload.run_ai_extraction:
        known_codes = store.list_machine_codes(user.factory_id)
        cache_key = store.cost_saver.hash_key(
            "sarvam-105b",
            {
                "text": wo.original_report_text,
                "machines": sorted(known_codes),
                "lang": wo.original_language,
            },
        )
        cached = store.cost_saver.get(cache_key)
        if cached is not None:
            extraction, req_id = cached
            store.cost_saver.record_cache_hit("sarvam-105b", len(wo.original_report_text))
            wo.ai_records.append(
                AIProcessingRecord(
                    id=f"air-{uuid.uuid4().hex[:8]}",
                    product="sarvam-105b",
                    model_id=settings.sarvam_llm_model,
                    request_id=req_id,
                    status="CACHE_HIT",
                    latency_ms=0.0,
                    cache_hit=True,
                    timestamp=utc_now(),
                )
            )
            wo.ai_extracted = extraction
            wo.extraction_status = ExtractionStatus.COMPLETED
        elif settings.sarvam_configured:
            try:
                extraction, req_id, latency_ms = await llm.extract_breakdown(
                    report_text=wo.original_report_text,
                    known_machines=known_codes,
                    language_hint=wo.original_language,
                )
                store.cost_saver.record_live_call("sarvam-105b")
                store.cost_saver.set(cache_key, (extraction, req_id))
                wo.ai_records.append(
                    AIProcessingRecord(
                        id=f"air-{uuid.uuid4().hex[:8]}",
                        product="sarvam-105b",
                        model_id=settings.sarvam_llm_model,
                        request_id=req_id,
                        status="OK",
                        latency_ms=latency_ms,
                        cache_hit=False,
                        timestamp=utc_now(),
                    )
                )
                wo.ai_extracted = extraction
                wo.extraction_status = ExtractionStatus.COMPLETED
            except SarvamError as exc:
                store.cost_saver.record_failure("sarvam-105b")
                wo.extraction_status = ExtractionStatus.FAILED_MANUAL_FALLBACK
                wo.uncertainty_flags.append(
                    f"AI extraction unavailable ({exc.error_code or exc.status_code}); "
                    "continue manually."
                )
                wo.ai_records.append(
                    AIProcessingRecord(
                        id=f"air-{uuid.uuid4().hex[:8]}",
                        product="sarvam-105b",
                        model_id=settings.sarvam_llm_model,
                        request_id=exc.request_id,
                        status="ERROR_MANUAL_FALLBACK",
                        latency_ms=0.0,
                        cache_hit=False,
                        error_code=exc.error_code,
                        timestamp=utc_now(),
                    )
                )
        else:
            wo.extraction_status = ExtractionStatus.FAILED_MANUAL_FALLBACK
            wo.uncertainty_flags.append("Sarvam AI key not configured; manual intake active.")

        if wo.ai_extracted is not None:
            if not wo.machine_id and wo.ai_extracted.machine_code_candidate:
                matched = store.find_machine_by_code(
                    user.factory_id, wo.ai_extracted.machine_code_candidate
                )
                if matched:
                    wo.machine_id = matched.id
                else:
                    wo.uncertainty_flags.append(
                        f"AI suggested unknown machine '{wo.ai_extracted.machine_code_candidate}'."
                    )
            if not wo.reported_symptoms and wo.ai_extracted.reported_symptoms:
                wo.reported_symptoms = list(wo.ai_extracted.reported_symptoms)
            if (
                wo.reported_operating_status == OperatingStatus.UNKNOWN
                and wo.ai_extracted.reported_operating_status != OperatingStatus.UNKNOWN
            ):
                wo.reported_operating_status = wo.ai_extracted.reported_operating_status
            if "proposed_priority" not in payload.model_fields_set:
                wo.proposed_priority = wo.ai_extracted.proposed_priority
            wo.clarification_questions = list(wo.ai_extracted.clarification_questions)
            wo.uncertainty_flags.extend(wo.ai_extracted.uncertainty_flags)

        # Lightweight Sarvam Prism classification (routing suggestion only, 0 output tokens).
        if settings.sarvam_configured:
            prism_key = store.cost_saver.hash_key(
                "sarvam-prism", wo.original_report_text.strip().lower()
            )
            cached_prism = store.cost_saver.get(prism_key)
            if cached_prism is not None:
                wo.prism_classification = cached_prism.model_copy(
                    update={"cache_hit": True, "latency_ms": 0.0}
                )
                store.cost_saver.record_cache_hit("sarvam-prism", len(wo.original_report_text))
            else:
                try:
                    p_res = await prism.classify(wo.original_report_text)
                    wo.prism_classification = p_res
                    store.cost_saver.record_live_call("sarvam-prism")
                    store.cost_saver.set(prism_key, p_res)
                except SarvamError:
                    store.cost_saver.record_failure("sarvam-prism")

    # 3. Validate missing fields & check for duplicate open work orders on same machine.
    missing = _compute_missing_fields(wo)
    wo.missing_fields = missing
    if missing:
        wo.extraction_status = (
            ExtractionStatus.NEEDS_CLARIFICATION
            if wo.ai_extracted is not None
            else wo.extraction_status
        )
        if not wo.clarification_questions:
            if "machine_id" in missing:
                wo.clarification_questions.append("Which machine is experiencing the issue?")
            if "reported_symptoms" in missing:
                wo.clarification_questions.append("What abnormal symptom did you observe?")
            if "reported_operating_status" in missing:
                wo.clarification_questions.append(
                    "Is the machine STOPPED, RUNNING_DEGRADED, or INTERMITTENT?"
                )
        _append_status(
            wo,
            user,
            WorkOrderStatus.NEEDS_CLARIFICATION,
            f"Missing required fields: {', '.join(missing)}",
            store=store,
        )

    open_dups = store.find_open_work_orders_for_machine(
        user.factory_id, wo.machine_id, exclude_id=wo.id
    )
    wo.duplicate_open_work_order_ids = open_dups
    warning = (
        f"Warning: {len(open_dups)} open work order(s) already exist for this machine "
        f"({', '.join(open_dups)}). Verify before dispatching another technician."
        if open_dups
        else None
    )

    store.work_orders[wo.id] = wo
    store.idempotency_index[idem_key] = wo.id
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="WORK_ORDER_CREATED",
        entity_type="work_order",
        entity_id=wo.id,
        payload={
            "machine_id": wo.machine_id,
            "status": wo.status.value,
            "open_duplicates": open_dups,
        },
    )
    return WorkOrderCreateResponse(
        work_order=store.to_work_order_public(wo),
        duplicate_submission_prevented=False,
        open_issue_warning=warning,
    )


@router.patch("/{work_order_id}/transcript", response_model=WorkOrderPublic)
def correct_transcript(
    work_order_id: str,
    payload: TranscriptCorrectionRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.OPERATOR))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if wo.reporter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your work order.")
    if wo.status not in (WorkOrderStatus.DRAFT, WorkOrderStatus.NEEDS_CLARIFICATION):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Transcript can only be corrected before submission.",
        )
    # Keep transcript_raw immutable; store correction separately.
    wo.transcript_corrected = payload.transcript_corrected.strip()
    wo.updated_at = utc_now()
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="TRANSCRIPT_CORRECTED",
        entity_type="work_order",
        entity_id=wo.id,
        payload={"reason": payload.reason or "Operator correction"},
    )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/clarify", response_model=WorkOrderPublic)
def submit_clarification(
    work_order_id: str,
    payload: ClarificationRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.OPERATOR))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if wo.reporter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your work order.")
    if wo.status != WorkOrderStatus.NEEDS_CLARIFICATION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Work order is not awaiting clarification.",
        )
    if payload.machine_id:
        if store.get_machine(user.factory_id, payload.machine_id) is None:
            raise HTTPException(status_code=400, detail="Unknown machine_id for this factory.")
        wo.machine_id = payload.machine_id
    if payload.reported_symptoms is not None:
        wo.reported_symptoms = [s.strip() for s in payload.reported_symptoms if s.strip()]
    if payload.reported_operating_status is not None:
        wo.reported_operating_status = payload.reported_operating_status

    wo.clarification_qa.extend(payload.answers)
    wo.missing_fields = _compute_missing_fields(wo)
    wo.duplicate_open_work_order_ids = store.find_open_work_orders_for_machine(
        user.factory_id, wo.machine_id, exclude_id=wo.id
    )
    _append_status(
        wo,
        user,
        WorkOrderStatus.DRAFT,
        "Operator provided clarification answers",
        store=store,
    )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/submit", response_model=WorkOrderPublic)
def submit_work_order(
    work_order_id: str,
    payload: SubmitWorkOrderRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.OPERATOR))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if wo.reporter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your work order.")
    if not payload.confirm_original_reviewed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Operator must confirm the report before submitting.",
        )
    if payload.machine_id:
        if store.get_machine(user.factory_id, payload.machine_id) is None:
            raise HTTPException(status_code=400, detail="Unknown machine_id for this factory.")
        wo.machine_id = payload.machine_id
    if payload.reported_symptoms is not None:
        wo.reported_symptoms = [s.strip() for s in payload.reported_symptoms if s.strip()]
    if payload.reported_operating_status is not None:
        wo.reported_operating_status = payload.reported_operating_status
    if payload.proposed_priority is not None:
        wo.proposed_priority = payload.proposed_priority
    if payload.required_part_skus is not None:
        wo.required_part_skus = [s.strip().upper() for s in payload.required_part_skus if s.strip()]

    missing = _compute_missing_fields(wo)
    if missing:
        wo.missing_fields = missing
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Cannot submit incomplete report; missing: {', '.join(missing)}.",
        )

    wo.missing_fields = []
    wo.human_verified_fields["operator_confirmed_at"] = utc_now().isoformat()
    wo.duplicate_open_work_order_ids = store.find_open_work_orders_for_machine(
        user.factory_id, wo.machine_id, exclude_id=wo.id
    )
    _append_status(
        wo, user, WorkOrderStatus.SUBMITTED, "Operator confirmed and submitted", store=store
    )
    _append_status(
        wo,
        user,
        WorkOrderStatus.PENDING_APPROVAL,
        "Queued for supervisor review",
        store=store,
    )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/review", response_model=WorkOrderPublic)
def review_work_order(
    work_order_id: str,
    payload: SupervisorReviewRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.SUPERVISOR))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if payload.machine_id:
        if store.get_machine(user.factory_id, payload.machine_id) is None:
            raise HTTPException(status_code=400, detail="Unknown machine_id for this factory.")
        wo.machine_id = payload.machine_id
    if payload.reported_symptoms is not None:
        wo.reported_symptoms = [s.strip() for s in payload.reported_symptoms if s.strip()]
    if payload.reported_operating_status is not None:
        wo.reported_operating_status = payload.reported_operating_status
    if payload.proposed_priority is not None:
        wo.proposed_priority = payload.proposed_priority
    if payload.required_part_skus is not None:
        wo.required_part_skus = [s.strip().upper() for s in payload.required_part_skus if s.strip()]

    wo.supervisor_id = user.id
    wo.supervisor_decision_notes = payload.reason or None
    wo.human_verified_fields["supervisor_reviewed_at"] = utc_now().isoformat()

    if payload.decision == "APPROVE":
        wo.approved_at = utc_now()
        _append_status(
            wo,
            user,
            WorkOrderStatus.APPROVED,
            payload.reason or "Approved by supervisor",
            store=store,
        )
    elif payload.decision == "REJECT":
        _append_status(
            wo,
            user,
            WorkOrderStatus.REJECTED,
            payload.reason or "Rejected by supervisor",
            store=store,
        )
    else:
        if payload.clarification_questions:
            wo.clarification_questions = list(payload.clarification_questions)
        _append_status(
            wo,
            user,
            WorkOrderStatus.NEEDS_CLARIFICATION,
            payload.reason or "Supervisor requested clarification",
            store=store,
        )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/assign", response_model=WorkOrderPublic)
def assign_technician(
    work_order_id: str,
    payload: AssignTechnicianRequest,
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    tech = store.get_user(payload.technician_id)
    if tech is None or tech.factory_id != user.factory_id or tech.role != UserRole.TECHNICIAN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Technician not found in this factory.",
        )
    _append_status(wo, user, WorkOrderStatus.ASSIGNED, payload.reason, store=store)
    wo.assigned_technician_id = tech.id
    wo.activities.append(
        MaintenanceActivityEntry(
            id=f"act-{uuid.uuid4().hex[:8]}",
            actor_id=user.id,
            actor_name=user.full_name,
            actor_role=user.role,
            activity_type="ASSIGNED",
            notes=f"Assigned to {tech.full_name}",
            timestamp=utc_now(),
        )
    )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/accept", response_model=WorkOrderPublic)
def accept_work_order(
    work_order_id: str,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.TECHNICIAN))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if wo.assigned_technician_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Work order is assigned to a different technician.",
        )
    _append_status(
        wo, user, WorkOrderStatus.IN_PROGRESS, "Technician accepted task and started", store=store
    )
    wo.started_at = wo.started_at or utc_now()
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/progress", response_model=WorkOrderPublic)
def log_progress(
    work_order_id: str,
    payload: ProgressUpdateRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.TECHNICIAN))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if wo.assigned_technician_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not assigned to you.")
    if wo.status != WorkOrderStatus.IN_PROGRESS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Progress can only be logged when IN_PROGRESS.",
        )
    now = utc_now()
    wo.updated_at = now
    wo.activities.append(
        MaintenanceActivityEntry(
            id=f"act-{uuid.uuid4().hex[:8]}",
            actor_id=user.id,
            actor_name=user.full_name,
            actor_role=user.role,
            activity_type="PROGRESS",
            notes=payload.note.strip(),
            timestamp=now,
        )
    )
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="WORK_PROGRESS_LOGGED",
        entity_type="work_order",
        entity_id=wo.id,
        payload={"note": payload.note.strip()},
    )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/complete", response_model=WorkOrderPublic)
def complete_work_order(
    work_order_id: str,
    payload: CompleteWorkOrderRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.TECHNICIAN))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if wo.assigned_technician_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not assigned to you.")
    wo.work_performed_summary = payload.work_performed_summary.strip()
    wo.technician_notes = payload.technician_notes.strip() or None
    wo.completed_at = utc_now()

    if payload.parts_used:
        items_by_sku = {
            item.sku.upper(): item
            for item in store.inventory_items.values()
            if item.factory_id == wo.factory_id
        }
        # Aggregate requested quantities per SKU and validate stock atomically before mutating.
        requested_by_sku: dict[str, float] = {}
        for used in payload.parts_used:
            sku_key = used.sku.strip().upper()
            requested_by_sku[sku_key] = round(requested_by_sku.get(sku_key, 0.0) + used.qty, 2)

        for sku_key, req_qty in requested_by_sku.items():
            inv = items_by_sku.get(sku_key)
            if inv is not None and req_qty > inv.on_hand_qty:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Insufficient stock for SKU '{inv.sku}': "
                        f"requested {req_qty}, available {inv.on_hand_qty}."
                    ),
                )

        # Deduct validated quantities and record audit events.
        wo.parts_used = [p.model_dump() for p in payload.parts_used]
        for sku_key, req_qty in requested_by_sku.items():
            inv = items_by_sku.get(sku_key)
            if inv is None:
                continue
            new_qty = round(inv.on_hand_qty - req_qty, 2)
            metrics = compute_inventory_metrics(
                on_hand_qty=new_qty,
                reorder_point=inv.reorder_point,
                unit_cost_inr=inv.unit_cost_inr,
                avg_daily_usage=inv.avg_daily_usage,
                lead_time_days=inv.lead_time_days,
            )
            store.inventory_items[inv.id] = inv.model_copy(
                update={"on_hand_qty": new_qty, **metrics}
            )
            store.add_audit_event(
                factory_id=wo.factory_id,
                actor=user,
                event_type="SPARE_PART_CONSUMED",
                entity_type="inventory",
                entity_id=inv.id,
                payload={"work_order_id": wo.id, "sku": inv.sku, "qty_used": req_qty},
            )

    _append_status(
        wo,
        user,
        WorkOrderStatus.PENDING_VERIFICATION,
        "Technician submitted completion request",
        store=store,
    )
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/verify", response_model=WorkOrderPublic)
def verify_work_order(
    work_order_id: str,
    payload: VerifyWorkOrderRequest,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.SUPERVISOR))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    wo.verification_notes = payload.verification_notes.strip()
    if payload.decision == "CLOSE":
        wo.closed_at = utc_now()
        _append_status(wo, user, WorkOrderStatus.CLOSED, payload.verification_notes, store=store)
    else:
        _append_status(
            wo, user, WorkOrderStatus.IN_PROGRESS, payload.verification_notes, store=store
        )
        # Revert previously deducted spare parts so re-completion cannot double-deduct stock.
        if wo.parts_used:
            items_by_sku = {
                item.sku.upper(): item
                for item in store.inventory_items.values()
                if item.factory_id == wo.factory_id
            }
            for used in wo.parts_used:
                sku_raw = used["sku"] if isinstance(used, dict) else used.sku
                qty_raw = float(used["qty"] if isinstance(used, dict) else used.qty)
                inv = items_by_sku.get(str(sku_raw).strip().upper())
                if inv is None:
                    continue
                new_qty = round(inv.on_hand_qty + qty_raw, 2)
                metrics = compute_inventory_metrics(
                    on_hand_qty=new_qty,
                    reorder_point=inv.reorder_point,
                    unit_cost_inr=inv.unit_cost_inr,
                    avg_daily_usage=inv.avg_daily_usage,
                    lead_time_days=inv.lead_time_days,
                )
                store.inventory_items[inv.id] = inv.model_copy(
                    update={"on_hand_qty": new_qty, **metrics}
                )
                items_by_sku[inv.sku.upper()] = store.inventory_items[inv.id]
                store.add_audit_event(
                    factory_id=wo.factory_id,
                    actor=user,
                    event_type="SPARE_PART_REVERTED",
                    entity_type="inventory",
                    entity_id=inv.id,
                    payload={"work_order_id": wo.id, "sku": inv.sku, "qty_reverted": qty_raw},
                )
            wo.parts_used = []
    return store.to_work_order_public(wo)


@router.post("/{work_order_id}/cancel", response_model=WorkOrderPublic)
def cancel_work_order(
    work_order_id: str,
    payload: CancelWorkOrderRequest,
    user: Annotated[
        UserRecord,
        Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN)),
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> WorkOrderPublic:
    wo = _get_wo_for_factory(store, user.factory_id, work_order_id)
    if user.role == UserRole.OPERATOR and wo.reporter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your work order.")
    _append_status(wo, user, WorkOrderStatus.CANCELLED, payload.reason, store=store)
    return store.to_work_order_public(wo)
