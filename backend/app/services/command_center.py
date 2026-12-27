"""Consolidated Management Command Center linking all 4 pillars into one causal chain."""

from typing import Any

from app.repositories.in_memory import InMemoryFactoryStore
from app.schemas.operations_intel import StockHealth
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES


def _find_cost_pressure_for_part(
    store: InMemoryFactoryStore,
    factory_id: str,
    part_name: str,
    sku: str,
    supplier_name: str,
) -> dict[str, Any] | None:
    """Match an inventory SKU or supplier to factory-scoped inflation cost lines."""
    p_low = part_name.lower()
    s_low = sku.lower()
    sup_low = supplier_name.lower()
    for line in store.cost_lines.values():
        if line.factory_id != factory_id:
            continue
        l_name = line.item_name.lower()
        l_sup = line.supplier_name.lower()
        if (
            s_low in l_name
            or any(tok in l_name for tok in p_low.split() if len(tok) >= 4)
            or (sup_low and sup_low != "unspecified" and sup_low == l_sup)
        ):
            return {
                "cost_line_id": line.id,
                "item_name": line.item_name,
                "supplier_name": line.supplier_name,
                "inflation_percent": line.inflation_percent,
                "monthly_cost_impact_inr": line.monthly_cost_impact_inr,
                "severity": line.severity,
            }
    return None


def build_command_center(store: InMemoryFactoryStore, factory_id: str) -> dict[str, Any]:
    """Build verified end-to-end operational chains from factory-scoped live store records."""
    wos = [wo for wo in store.work_orders.values() if wo.factory_id == factory_id]
    wos.sort(key=lambda w: w.created_at, reverse=True)
    factory_inventory = [i for i in store.inventory_items.values() if i.factory_id == factory_id]
    items_by_sku = {i.sku.upper(): i for i in factory_inventory}
    jobs = [j for j in store.production_jobs.values() if j.factory_id == factory_id]
    reviews = [r for r in store.customer_feedback.values() if r.factory_id == factory_id]
    cost_lines = [c for c in store.cost_lines.values() if c.factory_id == factory_id]

    chains: list[dict[str, Any]] = []
    counted_po_skus: set[str] = set()
    total_po_exposure = 0.0
    total_downtime_cost = 0.0
    any_downtime_rated = False
    distinct_at_risk_jobs: set[str] = set()
    open_wo_has_linked_shortage = False

    for wo in wos:
        machine = store.machines.get(wo.machine_id) if wo.machine_id else None
        m_code = machine.machine_code if machine else None
        downtime = store.compute_downtime(wo)
        if downtime.estimated_downtime_cost_inr is not None:
            total_downtime_cost += downtime.estimated_downtime_cost_inr
            any_downtime_rated = True

        linked_jobs = [j for j in jobs if wo.machine_id and j.machine_id == wo.machine_id]
        part_skus = list(wo.required_part_skus)
        if not part_skus:
            seen: set[str] = set()
            for j in linked_jobs:
                for sku in j.required_skus:
                    if sku.upper() not in seen:
                        seen.add(sku.upper())
                        part_skus.append(sku.upper())

        spare_parts: list[dict[str, Any]] = []
        wo_po_cost = 0.0
        wo_has_shortage = False
        inflation_alerts: list[dict[str, Any]] = []
        for sku in part_skus:
            sku_key = sku.upper()
            inv = items_by_sku.get(sku_key)
            if inv is None:
                spare_parts.append(
                    {"sku": sku, "status": "UNTRACKED", "on_hand_qty": None, "po_cost_inr": 0.0}
                )
                continue
            spare_parts.append(
                {
                    "sku": inv.sku,
                    "name": inv.name,
                    "on_hand_qty": inv.on_hand_qty,
                    "stock_health": inv.stock_health.value,
                    "recommended_order_qty": inv.recommended_order_qty,
                    "po_cost_inr": inv.estimated_po_cost_inr,
                    "lead_time_days": inv.lead_time_days,
                    "supplier_name": inv.supplier_name,
                }
            )
            wo_po_cost += inv.estimated_po_cost_inr
            if sku_key not in counted_po_skus:
                counted_po_skus.add(sku_key)
                total_po_exposure += inv.estimated_po_cost_inr
            if inv.stock_health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON):
                wo_has_shortage = True
                pressure = _find_cost_pressure_for_part(
                    store, factory_id, inv.name, inv.sku, inv.supplier_name
                )
                if pressure and pressure["inflation_percent"] > 0:
                    inflation_alerts.append(pressure)

        is_open = wo.status in OPEN_WORK_ORDER_STATUSES
        if is_open and wo_has_shortage:
            open_wo_has_linked_shortage = True

        impacted_jobs = []
        for j in linked_jobs:
            if is_open or any(
                sp.get("stock_health") in ("CRITICAL_SHORTAGE", "REORDER_SOON")
                for sp in spare_parts
                if sp["sku"] in j.required_skus
            ):
                distinct_at_risk_jobs.add(j.job_code)
                impacted_jobs.append(
                    {
                        "job_code": j.job_code,
                        "product_name": j.product_name,
                        "target_qty": j.target_qty,
                        "due_date": j.due_date,
                        "risk_status": "AT_RISK",
                    }
                )

        customer_signals = []
        for j in impacted_jobs:
            p_low = j["product_name"].lower()
            for r in reviews:
                r_low = r.product_name.lower()
                if (r_low in p_low or p_low in r_low) and (
                    r.sentiment and r.sentiment.choice == "negative"
                ):
                    customer_signals.append(
                        {
                            "feedback_id": r.id,
                            "product_name": r.product_name,
                            "channel": r.channel.value,
                            "topic": r.topic.choice if r.topic else "unknown",
                            "sentiment": r.sentiment.choice,
                            "confidence": r.sentiment.confidence,
                            "snippet": r.text[:140],
                        }
                    )

        actions: list[str] = []
        if wo.status.value == "NEEDS_CLARIFICATION":
            actions.append(f"Complete missing breakdown details for {wo.id}.")
        elif wo.status.value == "PENDING_APPROVAL":
            actions.append(f"Supervisor review & approve {wo.id} for dispatch.")
        elif wo.status.value == "APPROVED":
            actions.append(f"Assign technician to {wo.id} ({m_code or 'machine'}).")
        elif wo.status.value == "PENDING_VERIFICATION":
            actions.append(f"Verify completed repair and close {wo.id}.")
        for sp in spare_parts:
            if sp.get("stock_health") in ("CRITICAL_SHORTAGE", "REORDER_SOON"):
                actions.append(
                    f"Raise PO for {sp['sku']}: {sp['recommended_order_qty']} units "
                    f"(est. ₹{sp['po_cost_inr']}, lead {sp['lead_time_days']}d)."
                )
        for ia in inflation_alerts:
            actions.append(
                f"Review supplier cost hike on {ia['item_name']} (+{ia['inflation_percent']}%)."
            )
        if impacted_jobs:
            codes = ", ".join(j["job_code"] for j in impacted_jobs)
            actions.append(f"Notify planner of delay risk on {codes}.")
        if customer_signals:
            actions.append(
                f"Cross-check quality inspection after {len(customer_signals)} negative "
                "customer signal(s)."
            )

        known_exposure = round(wo_po_cost + (downtime.estimated_downtime_cost_inr or 0.0), 2)
        chains.append(
            {
                "work_order_id": wo.id,
                "machine_code": m_code,
                "status": wo.status.value,
                "priority": wo.proposed_priority.value,
                "symptom_summary": wo.transcript_corrected or wo.original_report_text,
                "prism_category": (
                    wo.prism_classification.incident_type.choice
                    if wo.prism_classification
                    else None
                ),
                "spare_parts": spare_parts,
                "procurement_impact": {
                    "estimated_po_cost_inr": round(wo_po_cost, 2),
                    "inflation_alerts": inflation_alerts,
                },
                "production_impact": impacted_jobs,
                "financial_impact": {
                    "measured_downtime_minutes": downtime.total_downtime_minutes,
                    "estimated_downtime_cost_inr": downtime.estimated_downtime_cost_inr,
                    "estimated_procurement_cost_inr": round(wo_po_cost, 2),
                    "total_known_exposure_inr": known_exposure,
                },
                "customer_signals": customer_signals,
                "recommended_actions": actions,
            }
        )

    open_wos = sum(1 for wo in wos if wo.status in OPEN_WORK_ORDER_STATUSES)
    short_skus = sum(
        1
        for i in factory_inventory
        if i.stock_health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON)
    )
    high_inf = sum(1 for c in cost_lines if c.severity in ("HIGH", "MODERATE"))
    neg_reviews = sum(1 for r in reviews if r.sentiment and r.sentiment.choice == "negative")
    # Also include jobs at risk strictly due to short SKUs (even without a breakdown chain yet).
    for j in jobs:
        if any(
            (inv := items_by_sku.get(sku.upper())) is not None
            and inv.stock_health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON)
            for sku in j.required_skus
        ):
            distinct_at_risk_jobs.add(j.job_code)
    at_risk_count = len(distinct_at_risk_jobs)

    if open_wo_has_linked_shortage:
        overall_risk = "CRITICAL"
    elif open_wos > 0 or short_skus > 0 or high_inf > 0 or neg_reviews > 0:
        overall_risk = "ELEVATED"
    else:
        overall_risk = "STABLE"

    ai_usage = store.cost_saver.summary()
    return {
        "overall_risk_level": overall_risk,
        "domains": {
            "maintenance": {"total_work_orders": len(wos), "open_work_orders": open_wos},
            "inventory": {
                "total_skus": len(factory_inventory),
                "shortage_or_reorder_skus": short_skus,
                "estimated_po_exposure_inr": round(total_po_exposure, 2),
            },
            "cost_intelligence": {
                "tracked_cost_lines": len(cost_lines),
                "high_or_moderate_inflation_items": high_inf,
                "estimated_downtime_cost_inr": (
                    round(total_downtime_cost, 2) if any_downtime_rated else None
                ),
            },
            "market_intelligence": {
                "total_reviews": len(reviews),
                "negative_reviews": neg_reviews,
                "at_risk_production_jobs": at_risk_count,
            },
        },
        "ai_efficiency": ai_usage.model_dump(),
        "chains": chains,
        "note": (
            "All financial figures and links are computed deterministically from recorded "
            "work orders, inventory SKUs, owner-entered cost lines, and Prism-tagged feedback."
        ),
    }
