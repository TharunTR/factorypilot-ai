"""Executive Operations Intelligence API: Inflation/Margin, Inventory/Jobs, Customer Trends."""

import uuid
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.ai import get_llm_service
from app.api.deps import require_roles
from app.api.intelligence import get_prism_service
from app.core.config import Settings, get_settings
from app.integrations.sarvam import SarvamLLMService, SarvamPrismService
from app.integrations.sarvam.errors import SarvamError
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store, utc_now
from app.schemas.domain import UserRole
from app.schemas.operations_intel import (
    AIInsightRequest,
    AIInsightResponse,
    CostCategory,
    CostLineCreate,
    CostLinePublic,
    CustomerFeedbackCreate,
    CustomerFeedbackPublic,
    FeedbackChannel,
    InflationSummary,
    InventoryCategory,
    InventoryItemCreate,
    InventoryItemPublic,
    InventoryItemUpdate,
    InventoryOverviewResponse,
    ProductionJobCreate,
    ProductionJobPublic,
    StockHealth,
    TrendsSummaryResponse,
)
from app.services.operations_math import compute_cost_metrics, compute_inventory_metrics
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES

router = APIRouter(prefix="/ops", tags=["executive-ops"])

_ALLOWED_ROLES = (UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN)


def _evaluate_job_risk(
    store: InMemoryFactoryStore, factory_id: str, job: ProductionJobPublic
) -> ProductionJobPublic:
    """Live cross-link: flags job AT_RISK if its machine is down OR required SKU is short."""
    reasons: list[str] = []
    if job.machine_id:
        open_wos = [
            wo.id
            for wo in store.work_orders.values()
            if wo.factory_id == factory_id
            and wo.machine_id == job.machine_id
            and wo.status in OPEN_WORK_ORDER_STATUSES
        ]
        if open_wos:
            reasons.append(f"Machine has {len(open_wos)} open breakdown(s): {', '.join(open_wos)}")

    items_by_sku = {
        item.sku.upper(): item
        for item in store.inventory_items.values()
        if item.factory_id == factory_id
    }
    for sku in job.required_skus:
        inv = items_by_sku.get(sku.strip().upper())
        if inv is None:
            reasons.append(f"Required SKU '{sku}' not tracked in inventory")
        elif inv.stock_health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON):
            reasons.append(f"SKU '{inv.sku}' is {inv.stock_health.value} ({inv.on_hand_qty} left)")

    return job.model_copy(
        update={"risk_status": "AT_RISK" if reasons else "ON_TRACK", "risk_reasons": reasons}
    )


def _build_inflation_summary(
    store: InMemoryFactoryStore, factory_id: str
) -> InflationSummary:
    items = sorted(
        (c for c in store.cost_lines.values() if c.factory_id == factory_id),
        key=lambda i: i.monthly_cost_impact_inr,
        reverse=True,
    )
    baseline = round(sum(i.baseline_unit_cost_inr * i.monthly_volume for i in items), 2)
    current = round(sum(i.current_unit_cost_inr * i.monthly_volume for i in items), 2)
    impact = round(current - baseline, 2)
    weighted_pct = round((impact / baseline) * 100.0, 2) if baseline > 0 else 0.0
    high_pressure = [i for i in items if i.severity in ("HIGH", "MODERATE")]
    return InflationSummary(
        item_count=len(items),
        total_baseline_monthly_inr=baseline,
        total_current_monthly_inr=current,
        total_monthly_impact_inr=impact,
        weighted_inflation_percent=weighted_pct,
        high_pressure_items=high_pressure,
        items=items,
    )


def _build_inventory_overview(
    store: InMemoryFactoryStore, factory_id: str
) -> InventoryOverviewResponse:
    items = [i for i in store.inventory_items.values() if i.factory_id == factory_id]
    jobs = [
        _evaluate_job_risk(store, factory_id, j)
        for j in store.production_jobs.values()
        if j.factory_id == factory_id
    ]
    return InventoryOverviewResponse(
        total_items=len(items),
        total_inventory_value_inr=round(sum(i.inventory_value_inr for i in items), 2),
        critical_shortage_count=sum(
            1 for i in items if i.stock_health == StockHealth.CRITICAL_SHORTAGE
        ),
        reorder_soon_count=sum(1 for i in items if i.stock_health == StockHealth.REORDER_SOON),
        excess_stock_count=sum(1 for i in items if i.stock_health == StockHealth.EXCESS_STOCK),
        at_risk_jobs_count=sum(1 for j in jobs if j.risk_status == "AT_RISK"),
        items=items,
        jobs=jobs,
    )


def _build_trends_summary(
    store: InMemoryFactoryStore, factory_id: str
) -> TrendsSummaryResponse:
    reviews = sorted(
        (r for r in store.customer_feedback.values() if r.factory_id == factory_id),
        key=lambda r: r.created_at,
        reverse=True,
    )
    sent_counts = Counter(r.sentiment.choice for r in reviews if r.sentiment)
    topic_counts = Counter(r.topic.choice for r in reviews if r.topic)
    action_counts = Counter(r.action_signal.choice for r in reviews if r.action_signal)
    alerts = [
        f"{r.product_name}: {r.text[:100]}"
        for r in reviews
        if r.sentiment
        and r.sentiment.choice == "negative"
        and r.topic
        and r.topic.choice == "quality_defect"
    ]
    return TrendsSummaryResponse(
        total_reviews=len(reviews),
        sentiment_counts=dict(sent_counts),
        topic_counts=dict(topic_counts),
        action_signal_counts=dict(action_counts),
        negative_quality_alerts=alerts,
        feedback=reviews,
    )


# ---- 1. Inflation & Margin Shield ----


@router.get("/inflation", response_model=InflationSummary)
def get_inflation_summary(
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> InflationSummary:
    return _build_inflation_summary(store, user.factory_id)


@router.post("/inflation/items", response_model=CostLinePublic, status_code=status.HTTP_201_CREATED)
def add_cost_line(
    payload: CostLineCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> CostLinePublic:
    metrics = compute_cost_metrics(
        baseline_unit_cost_inr=payload.baseline_unit_cost_inr,
        current_unit_cost_inr=payload.current_unit_cost_inr,
        monthly_volume=payload.monthly_volume,
        current_selling_price_inr=payload.current_selling_price_inr,
        target_margin_percent=payload.target_margin_percent,
    )
    line = CostLinePublic(
        id=f"CST-{uuid.uuid4().hex[:6].upper()}",
        factory_id=user.factory_id,
        item_name=payload.item_name.strip(),
        category=payload.category,
        supplier_name=payload.supplier_name.strip(),
        baseline_unit_cost_inr=payload.baseline_unit_cost_inr,
        current_unit_cost_inr=payload.current_unit_cost_inr,
        monthly_volume=payload.monthly_volume,
        current_selling_price_inr=payload.current_selling_price_inr,
        target_margin_percent=payload.target_margin_percent,
        notes=payload.notes.strip(),
        created_at=utc_now(),
        **metrics,  # type: ignore[arg-type]
    )
    store.cost_lines[line.id] = line
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="COST_LINE_ADDED",
        entity_type="cost_line",
        entity_id=line.id,
        payload={"item": line.item_name, "inflation_percent": line.inflation_percent},
    )
    return line


# ---- 2. Inventory & Production Projects ----


@router.get("/inventory", response_model=InventoryOverviewResponse)
def get_inventory_overview(
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> InventoryOverviewResponse:
    return _build_inventory_overview(store, user.factory_id)


@router.post(
    "/inventory/items", response_model=InventoryItemPublic, status_code=status.HTTP_201_CREATED
)
def add_inventory_item(
    payload: InventoryItemCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> InventoryItemPublic:
    sku_upper = payload.sku.strip().upper()
    if any(
        i.factory_id == user.factory_id and i.sku.upper() == sku_upper
        for i in store.inventory_items.values()
    ):
        raise HTTPException(status_code=409, detail=f"SKU '{sku_upper}' already exists.")
    metrics = compute_inventory_metrics(
        on_hand_qty=payload.on_hand_qty,
        reorder_point=payload.reorder_point,
        unit_cost_inr=payload.unit_cost_inr,
        avg_daily_usage=payload.avg_daily_usage,
        lead_time_days=payload.lead_time_days,
    )
    item = InventoryItemPublic(
        id=f"INV-{uuid.uuid4().hex[:6].upper()}",
        factory_id=user.factory_id,
        sku=sku_upper,
        name=payload.name.strip(),
        category=payload.category,
        supplier_name=payload.supplier_name.strip(),
        on_hand_qty=payload.on_hand_qty,
        reorder_point=payload.reorder_point,
        unit_cost_inr=payload.unit_cost_inr,
        avg_daily_usage=payload.avg_daily_usage,
        lead_time_days=payload.lead_time_days,
        created_at=utc_now(),
        **metrics,  # type: ignore[arg-type]
    )
    store.inventory_items[item.id] = item
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="INVENTORY_ITEM_ADDED",
        entity_type="inventory",
        entity_id=item.id,
        payload={"sku": item.sku, "health": item.stock_health.value},
    )
    return item


@router.patch("/inventory/items/{item_id}", response_model=InventoryItemPublic)
def update_inventory_item(
    item_id: str,
    payload: InventoryItemUpdate,
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> InventoryItemPublic:
    existing = store.inventory_items.get(item_id)
    if existing is None or existing.factory_id != user.factory_id:
        raise HTTPException(status_code=404, detail="Inventory item not found.")
    updates = payload.model_dump(exclude_unset=True)
    merged = existing.model_copy(update=updates)
    metrics = compute_inventory_metrics(
        on_hand_qty=merged.on_hand_qty,
        reorder_point=merged.reorder_point,
        unit_cost_inr=merged.unit_cost_inr,
        avg_daily_usage=merged.avg_daily_usage,
        lead_time_days=merged.lead_time_days,
    )
    updated = merged.model_copy(update=metrics)
    store.inventory_items[item_id] = updated
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="INVENTORY_ITEM_UPDATED",
        entity_type="inventory",
        entity_id=item_id,
        payload=updates,
    )
    return updated


@router.post("/jobs", response_model=ProductionJobPublic, status_code=status.HTTP_201_CREATED)
def add_production_job(
    payload: ProductionJobCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> ProductionJobPublic:
    machine = store.get_machine(user.factory_id, payload.machine_id) if payload.machine_id else None
    if payload.machine_id and machine is None:
        raise HTTPException(status_code=400, detail="Unknown machine_id for this factory.")
    job = ProductionJobPublic(
        id=f"JOB-{uuid.uuid4().hex[:6].upper()}",
        factory_id=user.factory_id,
        job_code=payload.job_code.strip().upper(),
        product_name=payload.product_name.strip(),
        machine_id=payload.machine_id,
        machine_code=machine.machine_code if machine else None,
        target_qty=payload.target_qty,
        due_date=payload.due_date.strip(),
        required_skus=[s.strip().upper() for s in payload.required_skus if s.strip()],
        risk_status="ON_TRACK",
        risk_reasons=[],
        notes=payload.notes.strip(),
        created_at=utc_now(),
    )
    evaluated = _evaluate_job_risk(store, user.factory_id, job)
    store.production_jobs[evaluated.id] = evaluated
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="PRODUCTION_JOB_ADDED",
        entity_type="production_job",
        entity_id=evaluated.id,
        payload={"job_code": evaluated.job_code, "risk_status": evaluated.risk_status},
    )
    return evaluated


# ---- 3. Customer Trends & Sentiment ----


@router.get("/trends", response_model=TrendsSummaryResponse)
def get_trends_summary(
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> TrendsSummaryResponse:
    return _build_trends_summary(store, user.factory_id)


@router.post(
    "/trends/feedback",
    response_model=CustomerFeedbackPublic,
    status_code=status.HTTP_201_CREATED,
)
async def add_customer_feedback(
    payload: CustomerFeedbackCreate,
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    prism: Annotated[SarvamPrismService, Depends(get_prism_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerFeedbackPublic:
    sentiment = None
    topic = None
    action = None
    fallback_used = False
    model_used: str | None = None

    cache_key = store.cost_saver.hash_key("sarvam-prism", {"fb": payload.text.strip().lower()})
    cached = store.cost_saver.get(cache_key)
    if cached is not None:
        sentiment, topic, action = cached
        model_used = settings.sarvam_prism_model
        store.cost_saver.record_cache_hit("sarvam-prism", len(payload.text))
    elif settings.sarvam_configured:
        try:
            sentiment, topic, action, _lat = await prism.classify_feedback(payload.text)
            model_used = settings.sarvam_prism_model
            store.cost_saver.record_live_call("sarvam-prism")
            store.cost_saver.set(cache_key, (sentiment, topic, action))
        except SarvamError:
            fallback_used = True
            store.cost_saver.record_failure("sarvam-prism")
    else:
        fallback_used = True

    entry = CustomerFeedbackPublic(
        id=f"FDB-{uuid.uuid4().hex[:6].upper()}",
        factory_id=user.factory_id,
        product_name=payload.product_name.strip(),
        channel=payload.channel,
        text=payload.text.strip(),
        rating=payload.rating,
        sentiment=sentiment,
        topic=topic,
        action_signal=action,
        model=model_used,
        fallback_used=fallback_used,
        created_at=utc_now(),
    )
    store.customer_feedback[entry.id] = entry
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="CUSTOMER_FEEDBACK_LOGGED",
        entity_type="customer_feedback",
        entity_id=entry.id,
        payload={
            "product": entry.product_name,
            "sentiment": sentiment.choice if sentiment else "unclassified",
            "topic": topic.choice if topic else "unclassified",
        },
    )
    return entry


# ---- 4. Cross-Pillar AI Executive Insight ----


@router.post("/insight", response_model=AIInsightResponse)
async def generate_executive_insight(
    payload: AIInsightRequest,
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    llm: Annotated[SarvamLLMService, Depends(get_llm_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AIInsightResponse:
    if payload.pillar == "inflation":
        inf = _build_inflation_summary(store, user.factory_id)
        snap = {
            "items": inf.item_count,
            "monthly_impact_inr": inf.total_monthly_impact_inr,
            "weighted_inflation_percent": inf.weighted_inflation_percent,
            "top_pressure": [
                f"{i.item_name} (+{i.inflation_percent}%, ₹{i.monthly_cost_impact_inr}/mo)"
                for i in inf.high_pressure_items[:3]
            ],
        }
        fallback = (
            f"Monthly cost impact across {inf.item_count} tracked items is "
            f"INR {inf.total_monthly_impact_inr} ({inf.weighted_inflation_percent}% weighted). "
            f"High/moderate pressure items: {len(inf.high_pressure_items)}."
        )
    elif payload.pillar == "inventory":
        inv = _build_inventory_overview(store, user.factory_id)
        snap = {
            "total_items": inv.total_items,
            "inventory_value_inr": inv.total_inventory_value_inr,
            "critical_shortages": inv.critical_shortage_count,
            "reorder_soon": inv.reorder_soon_count,
            "excess_stock_items": inv.excess_stock_count,
            "at_risk_jobs": [
                f"{j.job_code} ({'; '.join(j.risk_reasons)})"
                for j in inv.jobs
                if j.risk_status == "AT_RISK"
            ],
        }
        fallback = (
            f"{inv.critical_shortage_count} critical shortages, {inv.reorder_soon_count} reorder "
            f"soon, and {inv.excess_stock_count} excess stock items across "
            f"INR {inv.total_inventory_value_inr}. At-risk jobs: {inv.at_risk_jobs_count}."
        )
    else:
        tr = _build_trends_summary(store, user.factory_id)
        snap = {
            "total_reviews": tr.total_reviews,
            "sentiment": tr.sentiment_counts,
            "topics": tr.topic_counts,
            "actions": tr.action_signal_counts,
            "negative_quality_alerts": tr.negative_quality_alerts[:3],
        }
        fallback = (
            f"Analyzed {tr.total_reviews} customer reviews. "
            f"Sentiment breakdown: {tr.sentiment_counts}. "
            f"Negative quality alerts: {len(tr.negative_quality_alerts)}."
        )

    if settings.sarvam_configured:
        try:
            text, _req_id, latency = await llm.generate_ops_insight(
                pillar=payload.pillar,
                stats_snapshot=snap,
                language_code=payload.language_code,
            )
            store.cost_saver.record_live_call("sarvam-105b")
            return AIInsightResponse(
                pillar=payload.pillar,
                insight_text=text,
                model=settings.sarvam_llm_conversations_model,
                fallback_used=False,
                latency_ms=latency,
            )
        except SarvamError:
            store.cost_saver.record_failure("sarvam-105b")

    return AIInsightResponse(
        pillar=payload.pillar,
        insight_text=fallback,
        model="deterministic-fallback",
        fallback_used=True,
    )


# ---- 5. Explicit Demo Sample Loader (clearly labeled sample records) ----


@router.post("/seed-demo")
async def seed_demo_data(
    user: Annotated[UserRecord, Depends(require_roles(*_ALLOWED_ROLES))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
    prism: Annotated[SarvamPrismService, Depends(get_prism_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    """Load clearly labeled sample records across all 3 executive pillars for live evaluation."""
    fid = user.factory_id
    if not any(c.factory_id == fid for c in store.cost_lines.values()):
        samples = [
            CostLineCreate(
                item_name="EN8 Steel Bar Stock",
                category=CostCategory.RAW_MATERIAL,
                supplier_name="Sample Vendor A",
                baseline_unit_cost_inr=78,
                current_unit_cost_inr=89,
                monthly_volume=1200,
                current_selling_price_inr=160,
                target_margin_percent=25,
                notes="DEMO SAMPLE: supplier revised price sheet",
            ),
            CostLineCreate(
                item_name="Inbound Freight (Pune-BLR)",
                category=CostCategory.FREIGHT,
                supplier_name="Sample Logistics B",
                baseline_unit_cost_inr=4200,
                current_unit_cost_inr=4650,
                monthly_volume=12,
                notes="DEMO SAMPLE: diesel surcharge",
            ),
            CostLineCreate(
                item_name="Carbide Inserts CNMG",
                category=CostCategory.TOOLING,
                supplier_name="Sample Tooling C",
                baseline_unit_cost_inr=310,
                current_unit_cost_inr=320,
                monthly_volume=100,
                notes="DEMO SAMPLE",
            ),
        ]
        for s in samples:
            add_cost_line(s, user, store)

    if not any(i.factory_id == fid for i in store.inventory_items.values()):
        inv_samples = [
            InventoryItemCreate(
                sku="BRG-6205",
                name="Spindle Bearing 6205",
                category=InventoryCategory.SPARE_PART,
                supplier_name="Sample Spares A",
                on_hand_qty=2,
                reorder_point=6,
                unit_cost_inr=850,
                avg_daily_usage=0.5,
                lead_time_days=10,
            ),
            InventoryItemCreate(
                sku="MAT-EN8-25",
                name="EN8 Round Bar 25mm",
                category=InventoryCategory.RAW_MATERIAL,
                supplier_name="Sample Vendor A",
                on_hand_qty=40,
                reorder_point=100,
                unit_cost_inr=89,
                avg_daily_usage=15,
                lead_time_days=5,
            ),
            InventoryItemCreate(
                sku="COOL-20L",
                name="Cutting Coolant Drum 20L",
                category=InventoryCategory.CONSUMABLE,
                supplier_name="Sample Fluids D",
                on_hand_qty=18,
                reorder_point=4,
                unit_cost_inr=3200,
                avg_daily_usage=0.1,
                lead_time_days=4,
            ),
        ]
        for s in inv_samples:
            add_inventory_item(s, user, store)

    if not any(j.factory_id == fid for j in store.production_jobs.values()):
        factory_machines = [m for m in store.machines.values() if m.factory_id == fid]
        sample_machine_id = (
            "mch-cnc-04"
            if any(m.id == "mch-cnc-04" for m in factory_machines)
            else (factory_machines[0].id if factory_machines else None)
        )
        add_production_job(
            ProductionJobCreate(
                job_code="PO-2026-104",
                product_name="Auto Shaft Flange Batch",
                machine_id=sample_machine_id,
                target_qty=500,
                due_date="2026-12-29",
                required_skus=["BRG-6205", "MAT-EN8-25"],
                notes="DEMO SAMPLE: Tier-1 dispatch deadline",
            ),
            user,
            store,
        )

    if not any(r.factory_id == fid for r in store.customer_feedback.values()):
        fb_samples = [
            CustomerFeedbackCreate(
                product_name="Auto Shaft Flange",
                channel=FeedbackChannel.DEALER,
                text="Batch arrived 2 days late and two flanges had surface chatter marks.",
                rating=2,
            ),
            CustomerFeedbackCreate(
                product_name="Precision Bracket",
                channel=FeedbackChannel.ECOMMERCE,
                text="Quality bahut acchi hai, eco-friendly recyclable packing pasand aayi!",
                rating=5,
            ),
            CustomerFeedbackCreate(
                product_name="Auto Shaft Flange",
                channel=FeedbackChannel.SOCIAL,
                text="Price badh gaya hai pichle month se, value check karna padega.",
                rating=3,
            ),
        ]
        for fb in fb_samples:
            await add_customer_feedback(fb, user, store, prism, settings)

    return {
        "seeded": True,
        "label": "DEMO SAMPLE DATA — replace with real factory records for production decisions.",
        "cost_lines": sum(1 for c in store.cost_lines.values() if c.factory_id == fid),
        "inventory_items": sum(1 for i in store.inventory_items.values() if i.factory_id == fid),
        "jobs": sum(1 for j in store.production_jobs.values() if j.factory_id == fid),
        "feedback": sum(1 for r in store.customer_feedback.values() if r.factory_id == fid),
    }
