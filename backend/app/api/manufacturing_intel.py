"""API router for the 5 structured Manufacturing Intelligence features."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.ai import get_llm_service, get_tts_service
from app.api.deps import get_current_user, require_roles
from app.api.intelligence import get_embedding_service, get_translate_service
from app.core.config import Settings, get_settings
from app.core.rate_limit import limit_ai_requests
from app.integrations.sarvam import (
    BulbulTTSService,
    EmbeddingGemmaService,
    MayuraTranslateService,
    SarvamLLMService,
)
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store
from app.schemas.domain import UserRole
from app.schemas.manufacturing_intel import (
    ActionPackRequest,
    ActionPackResponse,
    ConnectedImpactReport,
    CopilotQueryRequest,
    CopilotResponse,
    EarlyWarningReport,
    FactoryMemoryRequest,
    FactoryMemoryResponse,
    SimulatorRequest,
    SimulatorResponse,
)
from app.services.action_pack import build_action_pack
from app.services.copilot import run_factory_copilot
from app.services.cost_simulator import simulate_cost_consequences
from app.services.early_warnings import build_early_warnings
from app.services.factory_memory import search_factory_memory
from app.services.impact_report import build_connected_impact_report

router = APIRouter(prefix="/mfg-intel", tags=["manufacturing-intelligence"])


@router.get("/impact-report", response_model=ConnectedImpactReport)
def get_connected_impact_report(
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    machine_code: Annotated[str | None, Query()] = None,
) -> ConnectedImpactReport:
    """Return a 6-department connected impact view for the factory or a single machine."""
    return build_connected_impact_report(store, user.factory_id, machine_code=machine_code)


@router.get("/early-warnings", response_model=EarlyWarningReport)
def get_early_warnings(
    user: Annotated[
        UserRecord,
        Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN, UserRole.TECHNICIAN)),
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    repeat_threshold: Annotated[int, Query(ge=2, le=10)] = 2,
) -> EarlyWarningReport:
    """Detect recurring historical patterns (NOT real-time sensor failure prediction)."""
    return build_early_warnings(store, user.factory_id, repeat_threshold=repeat_threshold)


@router.post(
    "/memory/ask",
    response_model=FactoryMemoryResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def ask_factory_memory(
    payload: FactoryMemoryRequest,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    embedder: Annotated[EmbeddingGemmaService, Depends(get_embedding_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FactoryMemoryResponse:
    """Query historical breakdowns, repair notes, manuals, and spare-part records."""
    return await search_factory_memory(
        store=store,
        user=user,
        payload=payload,
        embedder=embedder,
        settings=settings,
    )


@router.post("/simulate", response_model=SimulatorResponse)
def simulate_response_options(
    payload: SimulatorRequest,
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> SimulatorResponse:
    """Compare Wait vs Alternative Supplier vs Reroute Machine deterministically."""
    return simulate_cost_consequences(store, user.factory_id, payload)


@router.post(
    "/copilot",
    response_model=CopilotResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def query_factory_copilot(
    payload: CopilotQueryRequest,
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    tts: Annotated[BulbulTTSService, Depends(get_tts_service)],
    embedder: Annotated[EmbeddingGemmaService, Depends(get_embedding_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopilotResponse:
    """Ask the controlled read-only Multilingual Factory Copilot (text or voice transcript)."""
    return await run_factory_copilot(
        store=store,
        user=user,
        payload=payload,
        llm=llm,
        tts=tts,
        embedder=embedder,
        settings=settings,
    )


@router.post(
    "/action-pack",
    response_model=ActionPackResponse,
    dependencies=[Depends(limit_ai_requests)],
)
async def generate_action_pack(
    payload: ActionPackRequest,
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    translator: Annotated[MayuraTranslateService, Depends(get_translate_service)],
    tts: Annotated[BulbulTTSService, Depends(get_tts_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ActionPackResponse:
    """Generate human-reviewed RFQ, customer notice, and shift-handover message drafts."""
    result = await build_action_pack(
        store=store,
        factory_id=user.factory_id,
        payload=payload,
        translator=translator,
        tts=tts,
        settings=settings,
    )
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="ACTION_PACK_GENERATED",
        entity_type="factory",
        entity_id=user.factory_id,
        payload={
            "language_code": payload.language_code,
            "machine_code": payload.machine_code,
            "include_audio": payload.include_audio,
        },
    )
    return result
