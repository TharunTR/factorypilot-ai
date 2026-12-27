"""Early Warning Intelligence: historical-pattern risk detection (not sensor prediction)."""

from collections import Counter

from app.repositories.in_memory import InMemoryFactoryStore, WorkOrderRecord
from app.schemas.manufacturing_intel import EarlyWarningReport, WarningSignal

_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "machine",
    "reported",
    "issue",
    "noise",
}


def _extract_symptom_tokens(wo: WorkOrderRecord) -> set[str]:
    tokens: set[str] = set()
    for sym in wo.reported_symptoms:
        for raw in sym.lower().replace(",", " ").replace("-", " ").split():
            if len(raw) >= 4 and raw not in _STOPWORDS:
                tokens.add(raw)
    if not tokens:
        text = (wo.transcript_corrected or wo.original_report_text).lower()
        for raw in text.replace(",", " ").replace(".", " ").split():
            if len(raw) >= 5 and raw not in _STOPWORDS:
                tokens.add(raw)
    return tokens


def build_early_warnings(
    store: InMemoryFactoryStore,
    factory_id: str,
    *,
    repeat_threshold: int = 2,
) -> EarlyWarningReport:
    """Detect recurring maintenance patterns strictly from recorded historical data."""
    wos_by_machine: dict[str, list[WorkOrderRecord]] = {}
    for wo in store.work_orders.values():
        if wo.factory_id != factory_id or not wo.machine_id:
            continue
        wos_by_machine.setdefault(wo.machine_id, []).append(wo)

    signals: list[WarningSignal] = []
    flagged_codes: set[str] = set()

    for machine_id, machine_wos in wos_by_machine.items():
        machine = store.machines.get(machine_id)
        m_code = machine.machine_code if machine else machine_id
        ordered = sorted(machine_wos, key=lambda w: w.created_at)

        # 1. Recurring symptom / complaint patterns on the same machine
        symptom_counts: Counter[str] = Counter()
        for wo in ordered:
            for tok in _extract_symptom_tokens(wo):
                symptom_counts[tok] += 1
        top_symptoms = [
            (tok, cnt) for tok, cnt in symptom_counts.most_common(2) if cnt >= repeat_threshold
        ]
        if len(ordered) >= repeat_threshold and top_symptoms:
            top_tok, top_cnt = top_symptoms[0]
            flagged_codes.add(m_code)
            signals.append(
                WarningSignal(
                    id=f"EW-{m_code}-SYM-{top_tok.upper()}",
                    machine_id=machine_id,
                    machine_code=m_code,
                    signal_type="RECURRING_BREAKDOWNS",
                    severity="HIGH" if top_cnt >= 3 else "MEDIUM",
                    title=(
                        f"{m_code}: recurring '{top_tok}' maintenance pattern ({top_cnt} reports)"
                    ),
                    evidence=[
                        f"{top_cnt} of {len(ordered)} recorded report(s) mention '{top_tok}'.",
                        "Work orders: " + ", ".join(w.id for w in ordered[-4:]),
                    ],
                    recommendation=(
                        f"{m_code} shows a recurring {top_tok}-related maintenance pattern. "
                        "Consider scheduling a preventive inspection."
                    ),
                )
            )

        # 2. Recurring Prism incident category
        cat_counts = Counter(
            wo.prism_classification.incident_type.choice
            for wo in ordered
            if wo.prism_classification is not None
        )
        for cat, cnt in cat_counts.items():
            if cnt >= repeat_threshold:
                flagged_codes.add(m_code)
                signals.append(
                    WarningSignal(
                        id=f"EW-{m_code}-CAT-{cat.upper()}",
                        machine_id=machine_id,
                        machine_code=m_code,
                        signal_type="RECURRING_CATEGORY",
                        severity="HIGH" if cnt >= 3 else "MEDIUM",
                        title=f"{m_code}: repeated '{cat}' incident classification ({cnt}x)",
                        evidence=[
                            f"Prism triage classified {cnt} report(s) as '{cat}'.",
                        ],
                        recommendation=(
                            f"Review historical {cat} repair notes for {m_code} "
                            "before the next shift."
                        ),
                    )
                )

        # 3. Shortening intervals between consecutive breakdowns (needs >= 3 reports)
        if len(ordered) >= 3:
            intervals_hours = [
                round((ordered[i].created_at - ordered[i - 1].created_at).total_seconds() / 3600, 2)
                for i in range(1, len(ordered))
            ]
            if intervals_hours[-1] < intervals_hours[0] and intervals_hours[0] > 0:
                flagged_codes.add(m_code)
                reduction_pct = round(
                    ((intervals_hours[0] - intervals_hours[-1]) / intervals_hours[0]) * 100, 1
                )
                signals.append(
                    WarningSignal(
                        id=f"EW-{m_code}-INTERVAL",
                        machine_id=machine_id,
                        machine_code=m_code,
                        signal_type="SHORTENING_INTERVAL",
                        severity="HIGH" if reduction_pct >= 40 else "MEDIUM",
                        title=f"{m_code}: time between reports shortened by {reduction_pct}%",
                        evidence=[
                            f"Earliest gap: {intervals_hours[0]}h → latest gap: "
                            f"{intervals_hours[-1]}h.",
                            f"Computed across {len(ordered)} chronological work orders.",
                        ],
                        recommendation=(
                            f"Repair intervals on {m_code} appear to be shortening. "
                            "Prioritize supervisor inspection and root-cause review."
                        ),
                    )
                )

        # 4. Repeated spare-part consumption / requests across work orders
        part_wo_counts: Counter[str] = Counter()
        part_qty_totals: Counter[str] = Counter()
        for wo in ordered:
            seen_skus: set[str] = set()
            for used in wo.parts_used:
                sku = str(used["sku"] if isinstance(used, dict) else used.sku).upper()
                qty = float(used["qty"] if isinstance(used, dict) else used.qty)
                part_qty_totals[sku] += qty
                seen_skus.add(sku)
            for req_sku in wo.required_part_skus:
                seen_skus.add(req_sku.upper())
            for sku in seen_skus:
                part_wo_counts[sku] += 1

        for sku, wo_cnt in part_wo_counts.items():
            if wo_cnt >= repeat_threshold:
                flagged_codes.add(m_code)
                qty_note = (
                    f"Total logged consumption: {round(part_qty_totals[sku], 2)} unit(s)."
                    if part_qty_totals[sku] > 0
                    else "Referenced in multiple breakdown work orders."
                )
                signals.append(
                    WarningSignal(
                        id=f"EW-{m_code}-PART-{sku}",
                        machine_id=machine_id,
                        machine_code=m_code,
                        signal_type="REPEATED_PART_CONSUMPTION",
                        severity="HIGH" if wo_cnt >= 3 else "MEDIUM",
                        title=f"{m_code}: SKU '{sku}' linked to {wo_cnt} separate breakdowns",
                        evidence=[
                            f"Appeared on {wo_cnt} work orders for {m_code}.",
                            qty_note,
                        ],
                        recommendation=(
                            f"Inspect why {sku} is repeatedly needed on {m_code} "
                            "and verify spare-part buffer stock."
                        ),
                    )
                )

    severity_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    signals.sort(key=lambda s: (severity_rank.get(s.severity, 3), s.machine_code, s.id))
    return EarlyWarningReport(
        factory_id=factory_id,
        total_signals=len(signals),
        machines_flagged=sorted(flagged_codes),
        signals=signals,
    )
