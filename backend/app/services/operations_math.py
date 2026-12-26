"""Pure deterministic math for inflation/margin shield and inventory risk (AI never computes)."""

from app.schemas.operations_intel import StockHealth


def compute_cost_metrics(
    *,
    baseline_unit_cost_inr: float,
    current_unit_cost_inr: float,
    monthly_volume: float,
    current_selling_price_inr: float | None,
    target_margin_percent: float,
) -> dict[str, float | str | None]:
    unit_delta = round(current_unit_cost_inr - baseline_unit_cost_inr, 2)
    inflation_pct = round((unit_delta / baseline_unit_cost_inr) * 100.0, 2)
    monthly_impact = round(unit_delta * monthly_volume, 2)

    suggested_price: float | None = None
    pass_through: float | None = None
    if target_margin_percent < 100.0:
        margin_factor = 1.0 - (target_margin_percent / 100.0)
        if margin_factor > 0:
            suggested_price = round(current_unit_cost_inr / margin_factor, 2)
            if current_selling_price_inr is not None:
                pass_through = round(max(0.0, suggested_price - current_selling_price_inr), 2)

    if inflation_pct >= 10.0:
        severity = "HIGH"
    elif inflation_pct >= 4.0:
        severity = "MODERATE"
    elif inflation_pct > 0.0:
        severity = "LOW"
    else:
        severity = "STABLE_OR_DOWN"

    return {
        "unit_delta_inr": unit_delta,
        "inflation_percent": inflation_pct,
        "monthly_cost_impact_inr": monthly_impact,
        "suggested_selling_price_inr": suggested_price,
        "pass_through_increase_inr": pass_through,
        "severity": severity,
    }


def compute_inventory_metrics(
    *,
    on_hand_qty: float,
    reorder_point: float,
    unit_cost_inr: float,
    avg_daily_usage: float,
    lead_time_days: int,
) -> dict[str, float | StockHealth | None]:
    value = round(on_hand_qty * unit_cost_inr, 2)
    days_of_cover = round(on_hand_qty / avg_daily_usage, 1) if avg_daily_usage > 0 else None

    if on_hand_qty <= 0 or (days_of_cover is not None and days_of_cover <= lead_time_days):
        health = StockHealth.CRITICAL_SHORTAGE
    elif on_hand_qty <= reorder_point:
        health = StockHealth.REORDER_SOON
    elif days_of_cover is not None and days_of_cover > 90:
        health = StockHealth.EXCESS_STOCK
    else:
        health = StockHealth.HEALTHY

    target_buffer = max(reorder_point * 2.0, avg_daily_usage * (lead_time_days + 14))
    rec_qty = (
        round(max(0.0, target_buffer - on_hand_qty), 2)
        if health in (StockHealth.CRITICAL_SHORTAGE, StockHealth.REORDER_SOON)
        else 0.0
    )
    est_po = round(rec_qty * unit_cost_inr, 2)

    return {
        "days_of_cover": days_of_cover,
        "stock_health": health,
        "inventory_value_inr": value,
        "recommended_order_qty": rec_qty,
        "estimated_po_cost_inr": est_po,
    }
