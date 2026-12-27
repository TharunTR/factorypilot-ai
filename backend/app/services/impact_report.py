"""Structured 6-department connected impact view derived from live Command Center chains."""

from app.repositories.in_memory import InMemoryFactoryStore
from app.schemas.manufacturing_intel import ConnectedImpactReport, DepartmentImpactView
from app.services.command_center import build_command_center
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES


def build_connected_impact_report(
    store: InMemoryFactoryStore,
    factory_id: str,
    *,
    machine_code: str | None = None,
) -> ConnectedImpactReport:
    """Build a 6-department impact breakdown from verified factory-scoped records."""
    cc = build_command_center(store, factory_id)
    chains = cc["chains"]
    normalized_filter = machine_code.strip().upper() if machine_code else None
    if normalized_filter:
        chains = [
            c for c in chains if (c.get("machine_code") or "").upper() == normalized_filter
        ]

    # Maintenance
    open_status_values = {s.value for s in OPEN_WORK_ORDER_STATUSES}
    open_chains = [c for c in chains if c["status"] in open_status_values]
    maint_items = [
        f"{c['work_order_id']} ({c['machine_code'] or 'TBD'}) — {c['status']}: "
        f"{c['symptom_summary']}"
        for c in open_chains[:5]
    ]
    maint_status = "CRITICAL" if any(c["priority"] == "CRITICAL" for c in open_chains) else (
        "AT_RISK" if open_chains else "NORMAL"
    )

    # Inventory (deduplicated across filtered chains)
    spares_by_sku: dict[str, dict] = {}
    for c in chains:
        for sp in c["spare_parts"]:
            spares_by_sku.setdefault(sp["sku"], sp)
    short_spares = [
        sp
        for sp in spares_by_sku.values()
        if sp.get("stock_health") in ("CRITICAL_SHORTAGE", "REORDER_SOON")
    ]
    inv_items = [
        (
            f"{sp['sku']}: {sp.get('on_hand_qty', 'untracked')} on hand "
            f"({sp.get('stock_health', 'UNTRACKED')})"
        )
        for sp in list(spares_by_sku.values())[:6]
    ]
    inv_status = "CRITICAL" if any(
        sp.get("stock_health") == "CRITICAL_SHORTAGE" for sp in short_spares
    ) else ("ATTENTION" if short_spares else "NORMAL")

    # Procurement (deduplicated PO exposure & inflation alerts)
    po_total = round(sum(float(sp.get("po_cost_inr") or 0.0) for sp in short_spares), 2)
    inf_by_id: dict[str, dict] = {}
    for c in chains:
        for ia in c["procurement_impact"]["inflation_alerts"]:
            inf_by_id.setdefault(ia["cost_line_id"], ia)
    proc_items = [
        (
            f"{sp['sku']}: order {sp.get('recommended_order_qty', 0)} "
            f"(lead {sp.get('lead_time_days', '?')}d, INR {sp.get('po_cost_inr', 0):,.2f})"
        )
        for sp in short_spares[:5]
    ]
    for ia in list(inf_by_id.values())[:4]:
        proc_items.append(
            f"Cost pressure: {ia['item_name']} (+{ia['inflation_percent']}%)"
        )
    proc_status = "AT_RISK" if short_spares else ("ATTENTION" if inf_by_id else "NORMAL")

    # Production
    jobs_by_code: dict[str, dict] = {}
    for c in chains:
        for j in c["production_impact"]:
            jobs_by_code.setdefault(j["job_code"], j)
    prod_items = [
        f"{j['job_code']} · {j['product_name']} ({j['target_qty']} pcs, due {j['due_date']})"
        for j in list(jobs_by_code.values())[:6]
    ]
    prod_status = "AT_RISK" if jobs_by_code else "NORMAL"

    # Finance
    dt_costs = [
        c["financial_impact"]["estimated_downtime_cost_inr"]
        for c in chains
        if c["financial_impact"]["estimated_downtime_cost_inr"] is not None
    ]
    total_dt_cost = round(sum(dt_costs), 2) if dt_costs else None
    total_inf_monthly = round(
        sum(float(ia["monthly_cost_impact_inr"]) for ia in inf_by_id.values()), 2
    )
    known_total = round((total_dt_cost or 0.0) + po_total, 2)
    fin_items = [
        (
            f"Measured downtime cost: INR {total_dt_cost:,.2f}"
            if total_dt_cost is not None
            else "Downtime cost: configure machine hourly INR rate to calculate."
        ),
        f"Estimated spare-part PO exposure: INR {po_total:,.2f}",
        f"Tracked monthly inflation impact (linked items): INR {total_inf_monthly:,.2f}",
    ]
    fin_status = "AT_RISK" if known_total > 0 else "NORMAL"

    # Customer operations
    signals_by_id: dict[str, dict] = {}
    for c in chains:
        for cs in c["customer_signals"]:
            signals_by_id.setdefault(cs["feedback_id"], cs)
    cust_items = [
        f"{cs['product_name']} ({cs['channel']} · {cs['topic']}): {cs['snippet']}"
        for cs in list(signals_by_id.values())[:5]
    ]
    cust_status = "AT_RISK" if signals_by_id else (
        "ATTENTION" if jobs_by_code else "NORMAL"
    )

    # Deduplicated recommended actions
    rec_actions: list[str] = []
    seen_actions: set[str] = set()
    for c in chains:
        for act in c["recommended_actions"]:
            if act not in seen_actions:
                seen_actions.add(act)
                rec_actions.append(act)

    departments = [
        DepartmentImpactView(
            department="maintenance",
            label="Maintenance",
            status=maint_status,  # type: ignore[arg-type]
            headline=f"{len(open_chains)} open breakdown(s)",
            metrics={"open_work_orders": len(open_chains), "total_work_orders": len(chains)},
            items=maint_items,
        ),
        DepartmentImpactView(
            department="inventory",
            label="Inventory",
            status=inv_status,  # type: ignore[arg-type]
            headline=f"{len(short_spares)} short / reorder SKU(s)",
            metrics={"linked_skus": len(spares_by_sku), "short_skus": len(short_spares)},
            items=inv_items,
        ),
        DepartmentImpactView(
            department="procurement",
            label="Procurement",
            status=proc_status,  # type: ignore[arg-type]
            headline=f"Est. PO INR {po_total:,.2f}",
            metrics={"estimated_po_cost_inr": po_total, "inflation_alerts": len(inf_by_id)},
            items=proc_items,
        ),
        DepartmentImpactView(
            department="production",
            label="Production",
            status=prod_status,  # type: ignore[arg-type]
            headline=f"{len(jobs_by_code)} job(s) potentially affected",
            metrics={"affected_jobs": len(jobs_by_code)},
            items=prod_items,
        ),
        DepartmentImpactView(
            department="finance",
            label="Finance",
            status=fin_status,  # type: ignore[arg-type]
            headline=f"Known exposure INR {known_total:,.2f}",
            metrics={
                "estimated_downtime_cost_inr": total_dt_cost,
                "estimated_po_cost_inr": po_total,
                "total_known_exposure_inr": known_total,
            },
            items=fin_items,
        ),
        DepartmentImpactView(
            department="customer_operations",
            label="Customer Operations",
            status=cust_status,  # type: ignore[arg-type]
            headline=f"{len(signals_by_id)} negative signal(s) on affected products",
            metrics={
                "negative_signals": len(signals_by_id),
                "orders_at_risk": len(jobs_by_code),
            },
            items=cust_items,
        ),
    ]

    return ConnectedImpactReport(
        factory_id=factory_id,
        overall_risk_level=cc["overall_risk_level"],
        machine_filter=normalized_filter,
        departments=departments,
        chain_count=len(chains),
        recommended_actions=rec_actions,
        note=cc["note"],
    )
