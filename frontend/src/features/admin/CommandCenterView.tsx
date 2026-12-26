import { useCallback, useEffect, useState } from "react";
import { ShiftBriefingCard } from "../../components/ShiftBriefingCard";
import { getCommandCenter, seedExecutiveDemoData } from "../../services/api";

interface CommandCenterViewProps {
  token: string;
  onNavigateTab: (tab: "command" | "executive" | "machines" | "intelligence" | "audit") => void;
}

const RISK_BADGE: Record<string, string> = {
  CRITICAL: "bg-red-600 text-white",
  ELEVATED: "bg-amber-500 text-slate-950",
  STABLE: "bg-emerald-600 text-white",
};

export function CommandCenterView({ token, onNavigateTab }: CommandCenterViewProps) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await getCommandCenter(token));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load Command Center");
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleSeed() {
    setBusy(true);
    try {
      await seedExecutiveDemoData(token);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Seed failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      {/* Header banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-slate-900 p-5 text-white shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold tracking-tight">Management Command Center</h2>
            {data && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                  RISK_BADGE[data.overall_risk_level] ?? "bg-slate-600 text-white"
                }`}
              >
                {data.overall_risk_level}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-300">
            Machine problem → Maintenance → Spare parts → Procurement → Production delay → ₹ Impact
            → Management action
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={load}
            className="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-800"
          >
            Refresh
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleSeed}
            className="rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            {busy ? "Loading..." : "Load Demo Sample Data"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-800">
          {error}
        </div>
      )}

      {/* 4 Connected Domain Pillars */}
      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <button
              type="button"
              onClick={() => onNavigateTab("machines")}
              className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-slate-400"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                1. Maintenance
              </div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {data.domains.maintenance.open_work_orders} open
              </div>
              <div className="text-xs text-slate-500">
                {data.domains.maintenance.total_work_orders} total work orders
              </div>
            </button>

            <button
              type="button"
              onClick={() => onNavigateTab("executive")}
              className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-slate-400"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                2. Inventory
              </div>
              <div className="mt-1 text-2xl font-bold text-red-700">
                {data.domains.inventory.shortage_or_reorder_skus} short
              </div>
              <div className="text-xs text-slate-500">
                Est. PO: ₹
                {Number(data.domains.inventory.estimated_po_exposure_inr).toLocaleString("en-IN")}
              </div>
            </button>

            <button
              type="button"
              onClick={() => onNavigateTab("executive")}
              className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-slate-400"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                3. Cost Intelligence
              </div>
              <div className="mt-1 text-2xl font-bold text-amber-700">
                {data.domains.cost_intelligence.high_or_moderate_inflation_items} pressure
              </div>
              <div className="text-xs text-slate-500">
                {data.domains.cost_intelligence.tracked_cost_lines} cost lines tracked
              </div>
            </button>

            <button
              type="button"
              onClick={() => onNavigateTab("executive")}
              className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-slate-400"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                4. Market Intelligence
              </div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {data.domains.market_intelligence.at_risk_production_jobs} at-risk
              </div>
              <div className="text-xs text-slate-500">
                {data.domains.market_intelligence.negative_reviews} negative of{" "}
                {data.domains.market_intelligence.total_reviews} reviews
              </div>
            </button>
          </div>

          <ShiftBriefingCard token={token} />

          {/* End-to-End Connected Causal Chains */}
          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">
              Connected Impact Chains ({data.chains.length})
            </h3>
            {data.chains.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
                No breakdown chains recorded yet. Submit a breakdown report as{" "}
                <strong>OPERATOR</strong> to trace its full impact across spare parts, production,
                cost, and customer feedback.
              </div>
            ) : (
              data.chains.map((chain: any) => (
                <article
                  key={chain.work_order_id}
                  className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="text-base font-bold text-slate-900">
                        {chain.work_order_id} · {chain.machine_code ?? "Unassigned"}
                      </span>
                      <span className="ml-2 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                        {chain.status}
                      </span>
                      {chain.prism_category && (
                        <span className="ml-1.5 rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-medium text-indigo-800">
                          {chain.prism_category}
                        </span>
                      )}
                    </div>
                    <div className="text-sm font-bold text-red-700">
                      Known Exposure: ₹
                      {Number(chain.financial_impact.total_known_exposure_inr).toLocaleString(
                        "en-IN"
                      )}
                    </div>
                  </div>

                  <p className="text-sm text-slate-700">{chain.symptom_summary}</p>

                  {/* Horizontal Causal Chain Steps */}
                  <div className="grid gap-2 text-xs md:grid-cols-4">
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <div className="font-semibold text-slate-500">Spare Parts</div>
                      {chain.spare_parts.length === 0 ? (
                        <p className="mt-1 text-slate-500">None linked</p>
                      ) : (
                        <ul className="mt-1 space-y-1">
                          {chain.spare_parts.map((sp: any) => (
                            <li key={sp.sku}>
                              <strong>{sp.sku}</strong>:{" "}
                              {sp.on_hand_qty !== null ? `${sp.on_hand_qty} left` : "untracked"}{" "}
                              {sp.stock_health && (
                                <span className="font-semibold text-red-700">
                                  ({sp.stock_health})
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <div className="font-semibold text-slate-500">Procurement & Inflation</div>
                      <p className="mt-1 font-medium text-slate-900">
                        Est. PO: ₹
                        {Number(chain.procurement_impact.estimated_po_cost_inr).toLocaleString(
                          "en-IN"
                        )}
                      </p>
                      {chain.procurement_impact.inflation_alerts.map((ia: any) => (
                        <p key={ia.cost_line_id} className="mt-0.5 text-amber-800">
                          {ia.item_name} (+{ia.inflation_percent}%)
                        </p>
                      ))}
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <div className="font-semibold text-slate-500">Production & Market</div>
                      {chain.production_impact.length === 0 ? (
                        <p className="mt-1 text-slate-500">No jobs impacted</p>
                      ) : (
                        chain.production_impact.map((j: any) => (
                          <p key={j.job_code} className="mt-1 text-red-800">
                            <strong>{j.job_code}</strong> · {j.product_name} (due {j.due_date})
                          </p>
                        ))
                      )}
                      {chain.customer_signals.map((cs: any) => (
                        <p key={cs.feedback_id} className="mt-1 text-amber-900">
                          Customer ({cs.topic}): {cs.snippet}
                        </p>
                      ))}
                    </div>

                    <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3">
                      <div className="font-semibold text-emerald-900">Recommended Actions</div>
                      {chain.recommended_actions.length === 0 ? (
                        <p className="mt-1 text-emerald-800">No urgent action required</p>
                      ) : (
                        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-emerald-950">
                          {chain.recommended_actions.map((act: string, i: number) => (
                            <li key={i}>{act}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                </article>
              ))
            )}
          </section>

          <p className="text-xs text-slate-500">{data.note}</p>
        </>
      )}
    </div>
  );
}
