"""Deterministic Cost Consequence Simulator comparing operational breakdown responses."""

from app.repositories.in_memory import InMemoryFactoryStore
from app.schemas.manufacturing_intel import (
    ScenarioOption,
    SimulatorRequest,
    SimulatorResponse,
)
from app.workflows.state_machine import OPEN_WORK_ORDER_STATUSES


def simulate_cost_consequences(
    store: InMemoryFactoryStore,
    factory_id: str,
    payload: SimulatorRequest,
) -> SimulatorResponse:
    """Compare Wait vs Alternative Supplier vs Reroute Machine using verified/supplied inputs."""
    missing: list[str] = []

    machine = store.get_machine(factory_id, payload.machine_id) if payload.machine_id else None
    if machine is None and payload.work_order_id:
        wo = store.work_orders.get(payload.work_order_id)
        if wo and wo.factory_id == factory_id and wo.machine_id:
            machine = store.machines.get(wo.machine_id)

    inv = None
    if payload.sku:
        target_sku = payload.sku.strip().upper()
        inv = next(
            (
                item
                for item in store.inventory_items.values()
                if item.factory_id == factory_id and item.sku.upper() == target_sku
            ),
            None,
        )

    # Resolve hourly downtime rate transparently (never invent a default rate).
    hourly_rate: float | None = None
    rate_source = "not_configured"
    if payload.hourly_downtime_rate_override_inr is not None:
        hourly_rate = payload.hourly_downtime_rate_override_inr
        rate_source = "owner_override"
    elif machine and machine.downtime_cost_per_hour_inr is not None:
        hourly_rate = machine.downtime_cost_per_hour_inr
        rate_source = f"machine_config:{machine.machine_code}"
    else:
        missing.append("Configure machine hourly downtime rate (or supply an override INR/hr).")

    qty = payload.order_qty
    if qty is None and inv is not None:
        qty = inv.recommended_order_qty if inv.recommended_order_qty > 0 else 1.0
    elif qty is None:
        qty = 1.0

    # --- Option A: Wait for existing supplier ---
    base_lead = (
        payload.baseline_lead_time_days
        if payload.baseline_lead_time_days is not None
        else (float(inv.lead_time_days) if inv else None)
    )
    base_unit_cost = (
        payload.baseline_unit_cost_inr
        if payload.baseline_unit_cost_inr is not None
        else (inv.unit_cost_inr if inv else 0.0)
    )
    if base_lead is None:
        missing.append("Provide baseline_lead_time_days (or select a tracked inventory SKU).")

    wait_hours = (
        round(base_lead * payload.operating_hours_per_day, 2) if base_lead is not None else None
    )
    wait_dt_cost = (
        round(wait_hours * hourly_rate, 2)
        if wait_hours is not None and hourly_rate is not None
        else None
    )
    wait_po_cost = round(qty * base_unit_cost, 2)
    wait_total = round(wait_dt_cost + wait_po_cost, 2) if wait_dt_cost is not None else None

    opt_wait = ScenarioOption(
        option_id="wait_existing_supplier",
        title="Wait for existing supplier",
        expected_downtime_hours=wait_hours,
        estimated_downtime_cost_inr=wait_dt_cost,
        estimated_purchase_cost_inr=wait_po_cost,
        estimated_additional_cost_inr=0.0,
        estimated_total_cost_inr=wait_total,
        schedule_impact=(
            f"Machine unavailable for ~{base_lead:g} day(s) ({wait_hours:g} operating hrs)."
            if base_lead is not None and wait_hours is not None
            else "Lead time missing — cannot compute downtime duration."
        ),
        assumptions=[
            f"Order qty: {qty:g} unit(s) @ INR {base_unit_cost:g}/unit.",
            f"Operating schedule: {payload.operating_hours_per_day:g} hr/day.",
            (
                f"Supplier: {inv.supplier_name}"
                if inv
                else "Baseline supplier from manual request input."
            ),
        ],
        available=wait_total is not None,
    )

    # --- Option B: Purchase from alternative supplier ---
    if payload.alt_unit_cost_inr is not None and payload.alt_lead_time_days is not None:
        alt_hours = round(payload.alt_lead_time_days * payload.operating_hours_per_day, 2)
        alt_dt_cost = round(alt_hours * hourly_rate, 2) if hourly_rate is not None else None
        alt_po_cost = round(qty * payload.alt_unit_cost_inr, 2)
        alt_total = (
            round(alt_dt_cost + alt_po_cost + payload.alt_shipping_cost_inr, 2)
            if alt_dt_cost is not None
            else None
        )
        sup_label = payload.alt_supplier_name or "Alternative supplier"
        opt_alt = ScenarioOption(
            option_id="alternative_supplier",
            title=f"Purchase from {sup_label}",
            expected_downtime_hours=alt_hours,
            estimated_downtime_cost_inr=alt_dt_cost,
            estimated_purchase_cost_inr=alt_po_cost,
            estimated_additional_cost_inr=round(payload.alt_shipping_cost_inr, 2),
            estimated_total_cost_inr=alt_total,
            schedule_impact=(
                f"Shorter wait of ~{payload.alt_lead_time_days:g} day(s) "
                f"({alt_hours:g} operating hrs)."
            ),
            assumptions=[
                f"Quote: {qty:g} unit(s) @ INR {payload.alt_unit_cost_inr:g}/unit.",
                f"Expedited shipping/fees: INR {payload.alt_shipping_cost_inr:g}.",
            ],
            available=alt_total is not None,
        )
    else:
        opt_alt = ScenarioOption(
            option_id="alternative_supplier",
            title="Purchase from alternative supplier",
            schedule_impact="Enter alternative supplier unit cost and lead time to compare.",
            assumptions=["No alternative supplier quote provided yet."],
            available=False,
        )

    # --- Option C: Reroute to another available machine ---
    alt_machine = (
        store.get_machine(factory_id, payload.alternate_machine_id)
        if payload.alternate_machine_id
        else None
    )
    if alt_machine is not None:
        open_on_alt = sum(
            1
            for wo in store.work_orders.values()
            if wo.factory_id == factory_id
            and wo.machine_id == alt_machine.id
            and wo.status in OPEN_WORK_ORDER_STATUSES
        )
        reroute_hours = round(payload.changeover_hours, 2)
        reroute_dt_cost = (
            round(reroute_hours * hourly_rate, 2) if hourly_rate is not None else None
        )
        reroute_total = (
            round(reroute_dt_cost + payload.rescheduling_cost_inr, 2)
            if reroute_dt_cost is not None
            else None
        )
        conflict_note = (
            f" Warning: {alt_machine.machine_code} currently has {open_on_alt} open work order(s)."
            if open_on_alt > 0
            else f" {alt_machine.machine_code} has no open breakdowns."
        )
        opt_reroute = ScenarioOption(
            option_id="reroute_machine",
            title=f"Reroute production to {alt_machine.machine_code}",
            expected_downtime_hours=reroute_hours,
            estimated_downtime_cost_inr=reroute_dt_cost,
            estimated_purchase_cost_inr=0.0,
            estimated_additional_cost_inr=round(payload.rescheduling_cost_inr, 2),
            estimated_total_cost_inr=reroute_total,
            schedule_impact=(
                f"Setup/changeover ~{reroute_hours:g} hr(s); original machine still awaits repair."
                f"{conflict_note}"
            ),
            assumptions=[
                f"Target machine: {alt_machine.machine_code} ({alt_machine.location_zone}).",
                f"Rescheduling/labor allowance: INR {payload.rescheduling_cost_inr:g}.",
                "Assumes alternate machine is technically compatible with the job.",
            ],
            available=reroute_total is not None and open_on_alt == 0,
        )
    else:
        opt_reroute = ScenarioOption(
            option_id="reroute_machine",
            title="Reroute to another available machine",
            schedule_impact=(
                "Select an alternate machine to compare changeover & rescheduling cost."
            ),
            assumptions=["No alternate machine selected."],
            available=False,
        )

    scenarios = [opt_wait, opt_alt, opt_reroute]
    comparable = [s for s in scenarios if s.available and s.estimated_total_cost_inr is not None]
    if comparable:
        best = min(comparable, key=lambda s: s.estimated_total_cost_inr or 0.0)
        recommended_id = best.option_id
        reason = (
            f"Lowest estimated total cost among available options: {best.title} "
            f"(est. INR {best.estimated_total_cost_inr:,.2f})."
        )
    else:
        recommended_id = None
        reason = "Supply missing downtime rate or scenario inputs to identify the lowest-cost path."

    return SimulatorResponse(
        machine_code=machine.machine_code if machine else None,
        sku=inv.sku if inv else (payload.sku.strip().upper() if payload.sku else None),
        hourly_rate_inr=hourly_rate,
        hourly_rate_source=rate_source,
        scenarios=scenarios,
        recommended_option_id=recommended_id,
        recommendation_reason=reason,
        missing_assumptions=missing,
    )
