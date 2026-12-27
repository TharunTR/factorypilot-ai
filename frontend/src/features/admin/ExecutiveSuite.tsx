import { useCallback, useEffect, useState } from "react";
import {
  addCostLine,
  addCustomerFeedback,
  addInventoryItem,
  getExecutiveInsight,
  getInflationSummary,
  getInventoryOverview,
  getTrendsSummary,
  seedExecutiveDemoData,
} from "../../services/api";

interface ExecutiveSuiteProps {
  token: string;
}

const HEALTH_STYLE: Record<string, string> = {
  CRITICAL_SHORTAGE: "bg-red-100 text-red-800",
  REORDER_SOON: "bg-amber-100 text-amber-900",
  EXCESS_STOCK: "bg-purple-100 text-purple-800",
  HEALTHY: "bg-emerald-100 text-emerald-800",
};

export function ExecutiveSuite({ token }: ExecutiveSuiteProps) {
  const [pillar, setPillar] = useState<"inflation" | "inventory" | "trends">("inflation");
  const [inflation, setInflation] = useState<any>(null);
  const [inventory, setInventory] = useState<any>(null);
  const [trends, setTrends] = useState<any>(null);
  const [insight, setInsight] = useState<{
    pillar: string;
    insight_text: string;
    model: string;
    latency_ms: number;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Forms
  const [cName, setCName] = useState("");
  const [cBase, setCBase] = useState("");
  const [cCurr, setCCurr] = useState("");
  const [cVol, setCVol] = useState("100");
  const [cPrice, setCPrice] = useState("");

  const [iSku, setISku] = useState("");
  const [iName, setIName] = useState("");
  const [iQty, setIQty] = useState("");
  const [iRop, setIRop] = useState("");
  const [iCost, setICost] = useState("");
  const [iUse, setIUse] = useState("1");

  const [fProd, setFProd] = useState("");
  const [fText, setFText] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [inf, inv, tr] = await Promise.all([
        getInflationSummary(token),
        getInventoryOverview(token),
        getTrendsSummary(token),
      ]);
      setInflation(inf);
      setInventory(inv);
      setTrends(tr);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load executive metrics");
    }
  }, [token]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleSeedDemo() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await seedExecutiveDemoData(token);
      setNotice("Loaded DEMO SAMPLE DATA (clearly labeled). Replace with real plant entries.");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Seed failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleInsight() {
    setBusy(true);
    setError(null);
    try {
      setInsight(await getExecutiveInsight(token, pillar, "en-IN"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Insight generation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddCost() {
    setError(null);
    try {
      await addCostLine(token, {
        item_name: cName.trim(),
        category: "RAW_MATERIAL",
        baseline_unit_cost_inr: Number(cBase),
        current_unit_cost_inr: Number(cCurr),
        monthly_volume: Number(cVol),
        current_selling_price_inr: cPrice ? Number(cPrice) : null,
      });
      setCName("");
      setCBase("");
      setCCurr("");
      setCPrice("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to add cost line");
    }
  }

  async function handleAddInventory() {
    setError(null);
    try {
      await addInventoryItem(token, {
        sku: iSku.trim(),
        name: iName.trim(),
        category: "SPARE_PART",
        on_hand_qty: Number(iQty),
        reorder_point: Number(iRop),
        unit_cost_inr: Number(iCost),
        avg_daily_usage: Number(iUse),
      });
      setISku("");
      setIName("");
      setIQty("");
      setIRop("");
      setICost("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to add SKU");
    }
  }

  async function handleAddFeedback() {
    setBusy(true);
    setError(null);
    try {
      await addCustomerFeedback(token, {
        product_name: fProd.trim() || "General Product",
        channel: "ECOMMERCE",
        text: fText.trim(),
      });
      setFProd("");
      setFText("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to analyze feedback");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "inflation", label: "Inflation & Margin Shield" },
            { id: "inventory", label: "Inventory & Job Risk" },
            { id: "trends", label: "Customer Trends & Sentiment" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setPillar(item.id as typeof pillar);
                setInsight(null);
              }}
              className={`rounded-lg px-3.5 py-2 text-xs font-semibold ${
                pillar === item.id
                  ? "bg-slate-900 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={handleInsight}
            className="rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            {busy ? "Analyzing..." : "AI Executive Brief"}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleSeedDemo}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Load Demo Sample Data
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
          {notice}
        </div>
      )}

      {insight && insight.pillar === pillar && (
        <div className="rounded-xl bg-slate-900 p-4 text-white">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-emerald-400">
            {insight.model} · {insight.latency_ms}ms
          </div>
          <p className="mt-1 text-sm leading-relaxed">{insight.insight_text}</p>
        </div>
      )}

      {/* PILLAR 1: INFLATION & MARGIN SHIELD */}
      {pillar === "inflation" && inflation && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Weighted Cost Inflation</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {inflation.weighted_inflation_percent}%
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Monthly Cost Impact</div>
              <div className="mt-1 text-2xl font-bold text-red-700">
                ₹{Number(inflation.total_monthly_impact_inr).toLocaleString("en-IN")}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">High/Moderate Pressure Items</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {inflation.high_pressure_items.length}
              </div>
            </div>
          </div>

          <div className="grid gap-2 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-7">
            <input
              placeholder="Item / Material"
              value={cName}
              onChange={(e) => setCName(e.target.value)}
              className="rounded border border-slate-300 px-2.5 py-1.5 text-xs sm:col-span-2"
            />
            <input
              type="number"
              placeholder="Old ₹/unit"
              value={cBase}
              onChange={(e) => setCBase(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="New ₹/unit"
              value={cCurr}
              onChange={(e) => setCCurr(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="Vol / mo"
              value={cVol}
              onChange={(e) => setCVol(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="Sell ₹ (opt)"
              value={cPrice}
              onChange={(e) => setCPrice(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <button
              type="button"
              disabled={!cName.trim() || !cBase || !cCurr}
              onClick={handleAddCost}
              className="rounded bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              Add Line
            </button>
          </div>

          <div className="space-y-2">
            {inflation.items.map((item: any) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-4 text-xs"
              >
                <div>
                  <strong className="text-sm text-slate-900">{item.item_name}</strong> ·{" "}
                  {item.category} · {item.supplier_name}
                  <div className="text-slate-500">
                    ₹{item.baseline_unit_cost_inr} → ₹{item.current_unit_cost_inr} ×{" "}
                    {item.monthly_volume}/mo · Suggested sell price ({item.target_margin_percent}%
                    margin):{" "}
                    <strong>₹{item.suggested_selling_price_inr ?? "—"}</strong>
                    {item.pass_through_increase_inr !== null
                      ? ` (+₹${item.pass_through_increase_inr}/unit pass-through)`
                      : ""}
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-bold text-slate-900">
                    +{item.inflation_percent}% (₹{item.monthly_cost_impact_inr}/mo)
                  </div>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold">
                    {item.severity}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* PILLAR 2: INVENTORY & PRODUCTION JOB RISK */}
      {pillar === "inventory" && inventory && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Inventory Value</div>
              <div className="mt-1 text-xl font-bold text-slate-900">
                ₹{Number(inventory.total_inventory_value_inr).toLocaleString("en-IN")}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Critical Shortages</div>
              <div className="mt-1 text-xl font-bold text-red-700">
                {inventory.critical_shortage_count}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Excess Stock SKUs</div>
              <div className="mt-1 text-xl font-bold text-purple-700">
                {inventory.excess_stock_count}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">At-Risk Production Jobs</div>
              <div className="mt-1 text-xl font-bold text-amber-700">
                {inventory.at_risk_jobs_count}
              </div>
            </div>
          </div>

          {inventory.jobs.length > 0 && (
            <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Production Jobs (Cross-Linked to Live Breakdowns & Stock)
              </h4>
              {inventory.jobs.map((job: any) => (
                <div
                  key={job.id}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">
                      {job.job_code} · {job.product_name} ({job.target_qty} pcs · due {job.due_date})
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-semibold ${
                        job.risk_status === "AT_RISK"
                          ? "bg-red-100 text-red-800"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      {job.risk_status}
                    </span>
                  </div>
                  {job.risk_reasons.length > 0 && (
                    <ul className="mt-1 list-disc pl-4 text-red-800">
                      {job.risk_reasons.map((r: string, idx: number) => (
                        <li key={idx}>{r}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="grid gap-2 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-7">
            <input
              placeholder="SKU"
              value={iSku}
              onChange={(e) => setISku(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              placeholder="Part Name"
              value={iName}
              onChange={(e) => setIName(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="On Hand"
              value={iQty}
              onChange={(e) => setIQty(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="Reorder Pt"
              value={iRop}
              onChange={(e) => setIRop(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="₹/unit"
              value={iCost}
              onChange={(e) => setICost(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="Use/day"
              value={iUse}
              onChange={(e) => setIUse(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1.5 text-xs"
            />
            <button
              type="button"
              disabled={!iSku.trim() || !iName.trim() || !iQty || !iRop || !iCost}
              onClick={handleAddInventory}
              className="rounded bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              Add SKU
            </button>
          </div>

          <div className="space-y-2">
            {inventory.items.map((item: any) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-3.5 text-xs"
              >
                <div>
                  <strong className="text-slate-900">
                    {item.sku} · {item.name}
                  </strong>{" "}
                  · On hand: {item.on_hand_qty} (ROP {item.reorder_point}) · Cover:{" "}
                  {item.days_of_cover != null ? `${item.days_of_cover}d` : "—"} · Lead:{" "}
                  {item.lead_time_days}d
                </div>
                <div className="flex items-center gap-2">
                  {item.recommended_order_qty > 0 && (
                    <span className="text-slate-600">
                      Order {item.recommended_order_qty} (₹
                      {Number(item.estimated_po_cost_inr).toLocaleString("en-IN")})
                    </span>
                  )}
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-semibold ${
                      HEALTH_STYLE[item.stock_health] ?? "bg-slate-100 text-slate-800"
                    }`}
                  >
                    {item.stock_health}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* PILLAR 3: CUSTOMER TRENDS & SENTIMENT */}
      {pillar === "trends" && trends && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Reviews Analyzed</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{trends.total_reviews}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Positive</div>
              <div className="mt-1 text-2xl font-bold text-emerald-700">
                {trends.sentiment_counts.positive ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Negative</div>
              <div className="mt-1 text-2xl font-bold text-red-700">
                {trends.sentiment_counts.negative ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Quality Alerts</div>
              <div className="mt-1 text-2xl font-bold text-amber-700">
                {trends.negative_quality_alerts.length}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-4">
            <input
              placeholder="Product name"
              value={fProd}
              onChange={(e) => setFProd(e.target.value)}
              className="w-44 rounded border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Paste review in English, Hindi, Kannada, or Hinglish..."
              value={fText}
              onChange={(e) => setFText(e.target.value)}
              className="min-w-[220px] flex-1 rounded border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <button
              type="button"
              disabled={busy || fText.trim().length < 3}
              onClick={handleAddFeedback}
              className="rounded bg-slate-900 px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              Analyze (Prism)
            </button>
          </div>

          <div className="space-y-2">
            {trends.feedback.map((fb: any) => (
              <div
                key={fb.id}
                className="space-y-1 rounded-xl border border-slate-200 bg-white p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong className="text-slate-900">
                    {fb.product_name} · {fb.channel}
                  </strong>
                  <div className="flex flex-wrap gap-1.5">
                    {fb.sentiment && (
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold ${
                          fb.sentiment.choice === "positive"
                            ? "bg-emerald-100 text-emerald-800"
                            : fb.sentiment.choice === "negative"
                              ? "bg-red-100 text-red-800"
                              : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {fb.sentiment.choice} ({(fb.sentiment.confidence * 100).toFixed(0)}%)
                      </span>
                    )}
                    {fb.topic && (
                      <span className="rounded-full bg-indigo-100 px-2 py-0.5 font-medium text-indigo-800">
                        {fb.topic.choice}
                      </span>
                    )}
                    {fb.action_signal && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-900">
                        {fb.action_signal.choice}
                      </span>
                    )}
                  </div>
                </div>
                <p className="text-sm text-slate-700">{fb.text}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
