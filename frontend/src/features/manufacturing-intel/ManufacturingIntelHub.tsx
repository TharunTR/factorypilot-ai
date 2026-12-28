import { useCallback, useEffect, useState } from "react";
import { VoiceRecorder } from "../../components/VoiceRecorder";
import {
  askFactoryCopilot,
  askFactoryMemory,
  generateActionPack,
  getConnectedImpactReport,
  getEarlyWarnings,
  simulateCostConsequences,
  transcribeAudio,
} from "../../services/api";
import type {
  ActionPackResponse,
  ConnectedImpactReport,
  CopilotResponse,
  EarlyWarningReport,
  FactoryMemoryResponse,
  MachinePublic,
  SimulatorResponse,
} from "../../types/system";
import type { UiLang } from "../../utils/i18n";

interface ManufacturingIntelHubProps {
  token: string;
  machines: MachinePublic[];
  lang: UiLang;
}

const DEPT_STYLE: Record<string, string> = {
  CRITICAL: "border-red-300 bg-red-50/70",
  AT_RISK: "border-amber-300 bg-amber-50/70",
  ATTENTION: "border-indigo-200 bg-indigo-50/60",
  NORMAL: "border-emerald-200 bg-emerald-50/40",
};

const SEV_BADGE: Record<string, string> = {
  HIGH: "bg-red-100 text-red-800",
  MEDIUM: "bg-amber-100 text-amber-900",
  LOW: "bg-slate-100 text-slate-700",
};

const QUICK_COPILOT_QUESTIONS = [
  "Which machine had the highest downtime?",
  "Which spare parts are running low?",
  "What is the estimated financial impact of breakdowns?",
  "Give me the shift briefing in Kannada.",
  "Which machines show recurring breakdown patterns?",
  "Have we experienced this spindle vibration issue before?",
];

export function ManufacturingIntelHub({ token, machines, lang }: ManufacturingIntelHubProps) {
  const [tab, setTab] = useState<
    "impact" | "warnings" | "memory" | "simulator" | "copilot" | "action_pack"
  >("impact");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // 1. 6-Department Impact Report
  const [impactFilter, setImpactFilter] = useState("");
  const [impact, setImpact] = useState<ConnectedImpactReport | null>(null);

  // 2. Early Warning Intelligence
  const [warnings, setWarnings] = useState<EarlyWarningReport | null>(null);

  // 3. Factory Memory Engine
  const [memQuery, setMemQuery] = useState(
    "Have we experienced this spindle vibration issue before?"
  );
  const [memMachineId, setMemMachineId] = useState("");
  const [memory, setMemory] = useState<FactoryMemoryResponse | null>(null);

  // 4. Cost Consequence Simulator
  const [simMachineId, setSimMachineId] = useState(machines[0]?.id ?? "");
  const [simSku, setSimSku] = useState("BRG-6205");
  const [simQty, setSimQty] = useState("1");
  const [simOpHours, setSimOpHours] = useState("8");
  const [simBaseLead, setSimBaseLead] = useState("10");
  const [simBaseCost, setSimBaseCost] = useState("850");
  const [simRateOverride, setSimRateOverride] = useState("");
  const [simAltName, setSimAltName] = useState("Local Express Spares");
  const [simAltCost, setSimAltCost] = useState("1400");
  const [simAltLead, setSimAltLead] = useState("2");
  const [simAltShip, setSimAltShip] = useState("1200");
  const [simAltMachineId, setSimAltMachineId] = useState(machines[1]?.id ?? "");
  const [simChangeover, setSimChangeover] = useState("4");
  const [simReschedCost, setSimReschedCost] = useState("1500");
  const [simulation, setSimulation] = useState<SimulatorResponse | null>(null);

  // 5. Multilingual Factory Copilot
  const [copQuery, setCopQuery] = useState("Which spare parts are running low?");
  const [copLang, setCopLang] = useState<UiLang>(lang);
  const [copAudio, setCopAudio] = useState(true);
  const [copilot, setCopilot] = useState<CopilotResponse | null>(null);

  // 6. Action Dispatch Pack
  const [apLang, setApLang] = useState<UiLang>(lang);
  const [apMachine, setApMachine] = useState("");
  const [apAudio, setApAudio] = useState(true);
  const [actionPack, setActionPack] = useState<ActionPackResponse | null>(null);
  const [copiedKind, setCopiedKind] = useState<string | null>(null);

  const loadImpact = useCallback(async () => {
    try {
      setImpact(await getConnectedImpactReport(token, impactFilter || undefined));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load impact report");
    }
  }, [token, impactFilter]);

  const loadWarnings = useCallback(async () => {
    try {
      setWarnings(await getEarlyWarnings(token));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load early warnings");
    }
  }, [token]);

  useEffect(() => {
    if (tab === "impact") loadImpact();
    if (tab === "warnings") loadWarnings();
  }, [tab, loadImpact, loadWarnings]);

  async function handleAskMemory() {
    setBusy(true);
    setError(null);
    try {
      setMemory(await askFactoryMemory(token, memQuery.trim(), memMachineId || undefined));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Memory search failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleSimulate() {
    setBusy(true);
    setError(null);
    try {
      const res = await simulateCostConsequences(token, {
        machine_id: simMachineId || null,
        sku: simSku.trim() || null,
        order_qty: Number(simQty) || 1,
        operating_hours_per_day: Number(simOpHours) || 8,
        baseline_lead_time_days: simBaseLead !== "" ? Number(simBaseLead) : null,
        baseline_unit_cost_inr: simBaseCost !== "" ? Number(simBaseCost) : null,
        hourly_downtime_rate_override_inr: simRateOverride !== "" ? Number(simRateOverride) : null,
        alt_supplier_name: simAltName.trim() || null,
        alt_unit_cost_inr: simAltCost !== "" ? Number(simAltCost) : null,
        alt_lead_time_days: simAltLead !== "" ? Number(simAltLead) : null,
        alt_shipping_cost_inr: Number(simAltShip) || 0,
        alternate_machine_id: simAltMachineId || null,
        changeover_hours: Number(simChangeover) || 0,
        rescheduling_cost_inr: Number(simReschedCost) || 0,
      });
      setSimulation(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Simulation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleCopilot(queryOverride?: string) {
    const q = (queryOverride ?? copQuery).trim();
    if (q.length < 2) return;
    setBusy(true);
    setError(null);
    try {
      setCopilot(await askFactoryCopilot(token, q, copLang, copAudio));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Copilot query failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleCopilotVoice(file: File) {
    setBusy(true);
    setError(null);
    try {
      const stt = await transcribeAudio(
        token,
        file,
        "codemix",
        machines.map((m) => m.machine_code).join(", ")
      );
      setCopQuery(stt.transcript);
      if (stt.language_code === "hi-IN" || stt.language_code === "kn-IN") {
        setCopLang(stt.language_code);
      }
      setCopilot(
        await askFactoryCopilot(
          token,
          stt.transcript,
          stt.language_code === "hi-IN" || stt.language_code === "kn-IN"
            ? stt.language_code
            : copLang,
          copAudio
        )
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Voice query failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleBuildActionPack() {
    setBusy(true);
    setError(null);
    try {
      setActionPack(await generateActionPack(token, apLang, apMachine || undefined, apAudio));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to generate Action Dispatch Pack");
    } finally {
      setBusy(false);
    }
  }

  async function handleCopyMessage(kind: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKind(kind);
      window.setTimeout(() => setCopiedKind(null), 1800);
    } catch {
      setError("Copy failed — select and copy text manually.");
    }
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-900 p-4 text-white">
        <div>
          <h2 className="text-base font-bold">Manufacturing Intelligence Suite</h2>
          <p className="text-xs text-slate-300">
            6-Dept Impact · Early Warnings · Factory Memory · Cost Simulator · Copilot · Action Pack
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "impact", label: "1. 6-Dept Impact" },
            { id: "warnings", label: "2. Early Warnings" },
            { id: "memory", label: "3. Factory Memory" },
            { id: "simulator", label: "4. Cost Simulator" },
            { id: "copilot", label: "5. Factory Copilot" },
            { id: "action_pack", label: "6. Action Pack" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id as typeof tab);
                setError(null);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                tab === item.id
                  ? "bg-emerald-500 text-slate-950"
                  : "border border-slate-600 text-slate-100 hover:bg-slate-800"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-800">
          {error}
        </div>
      )}

      {/* 1. CONNECTED 6-DEPARTMENT IMPACT REPORT */}
      {tab === "impact" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Connected 6-Department Impact Report
              </h3>
              <p className="text-xs text-slate-500">
                One synchronized view across Maintenance, Inventory, Procurement, Production,
                Finance, and Customer Operations.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={impactFilter}
                onChange={(e) => setImpactFilter(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="">All machines</option>
                {machines.map((m) => (
                  <option key={m.id} value={m.machine_code}>
                    {m.machine_code}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={loadImpact}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50"
              >
                Refresh
              </button>
            </div>
          </div>

          {impact && (
            <>
              <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {impact.departments.map((d) => (
                  <div
                    key={d.department}
                    className={`space-y-2 rounded-xl border p-4 text-xs ${
                      DEPT_STYLE[d.status] ?? "border-slate-200 bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-slate-900">{d.label}</span>
                      <span className="rounded bg-white/80 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                        {d.status}
                      </span>
                    </div>
                    <div className="text-sm font-semibold text-slate-900">{d.headline}</div>
                    {d.items.length > 0 ? (
                      <ul className="list-disc space-y-0.5 pl-4 text-slate-700">
                        {d.items.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-slate-500">No active signals for this department.</p>
                    )}
                  </div>
                ))}
              </div>
              {impact.recommended_actions.length > 0 && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs">
                  <div className="font-semibold text-emerald-900">Coordinated Actions</div>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-emerald-950">
                    {impact.recommended_actions.map((a, i) => (
                      <li key={i}>{a}</li>
                    ))}
                  </ul>
                </div>
              )}
              <p className="text-[11px] text-slate-500">{impact.note}</p>
            </>
          )}
        </div>
      )}

      {/* 2. EARLY WARNING INTELLIGENCE */}
      {tab === "warnings" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Early Warning Intelligence</h3>
              <p className="text-xs text-slate-500">
                Recurring breakdowns, shortening intervals, repeated part usage, and repeated
                incident categories.
              </p>
            </div>
            <button
              type="button"
              onClick={loadWarnings}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50"
            >
              Re-scan History
            </button>
          </div>

          {warnings && (
            <>
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950">
                {warnings.methodology_note}
              </div>

              {warnings.signals.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-500">
                  No recurring warning patterns detected yet (requires 2+ reports on a machine).
                </p>
              ) : (
                <div className="space-y-2.5">
                  {warnings.signals.map((sig) => (
                    <div
                      key={sig.id}
                      className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-slate-900">{sig.title}</span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                            SEV_BADGE[sig.severity] ?? "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {sig.severity} · {sig.signal_type}
                        </span>
                      </div>
                      <ul className="list-disc pl-4 text-slate-700">
                        {sig.evidence.map((ev, i) => (
                          <li key={i}>{ev}</li>
                        ))}
                      </ul>
                      <p className="font-medium text-emerald-900">{sig.recommendation}</p>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* 3. FACTORY MEMORY ENGINE */}
      {tab === "memory" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Factory Memory Engine</h3>
            <p className="text-xs text-slate-500">
              Search breakdowns, technician repair notes, digitized manuals, and spare-part records
              using EmbeddingGemma 2 (with automatic keyword fallback).
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={memQuery}
              onChange={(e) => setMemQuery(e.target.value)}
              placeholder="Ask e.g. Have we experienced this spindle vibration issue before?"
              className="min-w-[240px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              value={memMachineId}
              onChange={(e) => setMemMachineId(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
            >
              <option value="">All machines</option>
              {machines.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.machine_code}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy || memQuery.trim().length < 2}
              onClick={handleAskMemory}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {busy ? "Searching..." : "Search Memory"}
            </button>
          </div>

          {memory && (
            <div className="space-y-3">
              <div className="rounded-lg bg-slate-900 p-3 text-xs text-white">
                <div className="text-[11px] font-semibold text-emerald-400">
                  {memory.model} · {memory.indexed_records} indexed record(s) · {memory.latency_ms}ms
                </div>
                <p className="mt-1 text-sm">{memory.synthesized_answer}</p>
              </div>
              <ul className="space-y-2">
                {memory.hits.map((h) => (
                  <li
                    key={`${h.source_type}-${h.source_id}-${h.title}`}
                    className="space-y-1 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        [{h.source_type.replace("_", " ")}] {h.title}
                        {h.machine_code ? ` · ${h.machine_code}` : ""}
                      </span>
                      <span className="rounded bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                        {(h.score * 100).toFixed(0)}% match
                      </span>
                    </div>
                    <p className="text-slate-700">{h.snippet}</p>
                    {h.resolution_summary && (
                      <p className="text-emerald-900">
                        <strong>Resolution:</strong> {h.resolution_summary}
                      </p>
                    )}
                    {h.parts_used.length > 0 && (
                      <p className="text-slate-600">
                        <strong>Parts:</strong> {h.parts_used.join(", ")}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
              <p className="text-[11px] text-slate-500">{memory.note}</p>
            </div>
          )}
        </div>
      )}

      {/* 4. COST CONSEQUENCE SIMULATOR */}
      {tab === "simulator" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Cost Consequence Simulator</h3>
            <p className="text-xs text-slate-500">
              Deterministic comparison before committing spend: Wait vs Alternative Supplier vs
              Reroute Machine.
            </p>
          </div>

          <div className="grid gap-2 text-xs sm:grid-cols-3 lg:grid-cols-4">
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Affected Machine</span>
              <select
                value={simMachineId}
                onChange={(e) => setSimMachineId(e.target.value)}
                className="w-full rounded border border-slate-300 px-2 py-1.5"
              >
                <option value="">Select machine</option>
                {machines.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.machine_code}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">SKU</span>
              <input
                value={simSku}
                onChange={(e) => setSimSku(e.target.value)}
                className="w-full rounded border border-slate-300 px-2 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Qty / Hrs per day</span>
              <div className="flex gap-1">
                <input
                  type="number"
                  value={simQty}
                  onChange={(e) => setSimQty(e.target.value)}
                  className="w-1/2 rounded border border-slate-300 px-2 py-1.5"
                  placeholder="Qty"
                />
                <input
                  type="number"
                  value={simOpHours}
                  onChange={(e) => setSimOpHours(e.target.value)}
                  className="w-1/2 rounded border border-slate-300 px-2 py-1.5"
                  placeholder="Hr/d"
                />
              </div>
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Rate override ₹/hr (opt)</span>
              <input
                type="number"
                value={simRateOverride}
                onChange={(e) => setSimRateOverride(e.target.value)}
                placeholder="Uses machine rate"
                className="w-full rounded border border-slate-300 px-2 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Opt A: Base Lead (d) / ₹</span>
              <div className="flex gap-1">
                <input
                  type="number"
                  value={simBaseLead}
                  onChange={(e) => setSimBaseLead(e.target.value)}
                  className="w-1/2 rounded border border-slate-300 px-2 py-1.5"
                />
                <input
                  type="number"
                  value={simBaseCost}
                  onChange={(e) => setSimBaseCost(e.target.value)}
                  className="w-1/2 rounded border border-slate-300 px-2 py-1.5"
                />
              </div>
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Opt B: Alt Supplier</span>
              <input
                value={simAltName}
                onChange={(e) => setSimAltName(e.target.value)}
                className="w-full rounded border border-slate-300 px-2 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Opt B: ₹ / Lead (d) / Ship ₹</span>
              <div className="flex gap-1">
                <input
                  type="number"
                  value={simAltCost}
                  onChange={(e) => setSimAltCost(e.target.value)}
                  className="w-1/3 rounded border border-slate-300 px-1.5 py-1.5"
                />
                <input
                  type="number"
                  value={simAltLead}
                  onChange={(e) => setSimAltLead(e.target.value)}
                  className="w-1/3 rounded border border-slate-300 px-1.5 py-1.5"
                />
                <input
                  type="number"
                  value={simAltShip}
                  onChange={(e) => setSimAltShip(e.target.value)}
                  className="w-1/3 rounded border border-slate-300 px-1.5 py-1.5"
                />
              </div>
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Opt C: Alt Machine / Hrs / ₹</span>
              <div className="flex gap-1">
                <select
                  value={simAltMachineId}
                  onChange={(e) => setSimAltMachineId(e.target.value)}
                  className="w-1/2 rounded border border-slate-300 px-1 py-1.5"
                >
                  <option value="">None</option>
                  {machines.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.machine_code}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  value={simChangeover}
                  onChange={(e) => setSimChangeover(e.target.value)}
                  className="w-1/4 rounded border border-slate-300 px-1 py-1.5"
                  placeholder="hr"
                />
                <input
                  type="number"
                  value={simReschedCost}
                  onChange={(e) => setSimReschedCost(e.target.value)}
                  className="w-1/4 rounded border border-slate-300 px-1 py-1.5"
                  placeholder="₹"
                />
              </div>
            </label>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={handleSimulate}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {busy ? "Simulating..." : "Compare 3 Response Options"}
          </button>

          {simulation && (
            <div className="space-y-3">
              {simulation.missing_assumptions.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <strong>Missing assumptions:</strong> {simulation.missing_assumptions.join(" ")}
                </div>
              )}
              <div className="rounded-lg bg-slate-900 p-3 text-xs text-white">
                <span className="font-semibold text-emerald-400">
                  Rate source: {simulation.hourly_rate_source}
                </span>
                <p className="mt-1 text-sm">{simulation.recommendation_reason}</p>
              </div>
              <div className="grid gap-3 md:grid-cols-3">
                {simulation.scenarios.map((s) => {
                  const isBest = simulation.recommended_option_id === s.option_id;
                  return (
                    <div
                      key={s.option_id}
                      className={`space-y-1.5 rounded-xl border p-4 text-xs ${
                        isBest
                          ? "border-emerald-500 bg-emerald-50/70"
                          : "border-slate-200 bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <strong className="text-slate-900">{s.title}</strong>
                        {isBest && (
                          <span className="rounded bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white">
                            LOWEST EST.
                          </span>
                        )}
                      </div>
                      <div className="text-lg font-bold text-slate-900">
                        {s.estimated_total_cost_inr !== null
                          ? `₹${s.estimated_total_cost_inr.toLocaleString("en-IN")}`
                          : "Needs rate / input"}
                      </div>
                      <p className="text-slate-700">{s.schedule_impact}</p>
                      <div className="text-slate-600">
                        Downtime: {s.expected_downtime_hours ?? "—"}h (
                        {s.estimated_downtime_cost_inr !== null
                          ? `₹${s.estimated_downtime_cost_inr.toLocaleString("en-IN")}`
                          : "—"}
                        ) · PO: ₹{s.estimated_purchase_cost_inr.toLocaleString("en-IN")} · Extra: ₹
                        {s.estimated_additional_cost_inr.toLocaleString("en-IN")}
                      </div>
                    </div>
                  );
                })}
              </div>
              <p className="text-[11px] text-slate-500">{simulation.disclaimer}</p>
            </div>
          )}
        </div>
      )}

      {/* 5. MULTILINGUAL FACTORY COPILOT */}
      {tab === "copilot" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Multilingual Factory Copilot
              </h3>
              <p className="text-xs text-slate-500">
                Ask by voice or text (English / Hindi / Kannada). Dispatches to safe read-only
                factory tools.
              </p>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <select
                value={copLang}
                onChange={(e) => setCopLang(e.target.value as UiLang)}
                className="rounded border border-slate-300 px-2 py-1"
              >
                <option value="en-IN">English</option>
                <option value="hi-IN">हिन्दी (Hindi)</option>
                <option value="kn-IN">ಕನ್ನಡ (Kannada)</option>
              </select>
              <label className="flex items-center gap-1 text-slate-700">
                <input
                  type="checkbox"
                  checked={copAudio}
                  onChange={(e) => setCopAudio(e.target.checked)}
                />
                Speak reply (Bulbul)
              </label>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {QUICK_COPILOT_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => {
                  setCopQuery(q);
                  handleCopilot(q);
                }}
                className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-[11px] text-slate-700 hover:bg-slate-100"
              >
                {q}
              </button>
            ))}
          </div>

          <VoiceRecorder lang={copLang} busy={busy} onAudioReady={handleCopilotVoice} />

          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={copQuery}
              onChange={(e) => setCopQuery(e.target.value)}
              placeholder="Ask anything about downtime, low stock, financial impact, warnings..."
              className="min-w-[240px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={busy || copQuery.trim().length < 2}
              onClick={() => handleCopilot()}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {busy ? "Thinking..." : "Ask Copilot"}
            </button>
          </div>

          {copilot && (
            <div className="space-y-3 rounded-xl bg-slate-900 p-4 text-white">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
                <span className="font-semibold text-emerald-400">
                  Tool: {copilot.tool_used} · {copilot.llm_model}
                  {copilot.llm_fallback_used ? " (fallback)" : ` · ${copilot.llm_latency_ms}ms`}
                </span>
                <span>{copilot.language_code}</span>
              </div>
              <p className="text-sm leading-relaxed">{copilot.answer_text}</p>
              {copilot.audio_base64 && (
                <audio
                  controls
                  src={`data:audio/${copilot.audio_codec};base64,${copilot.audio_base64}`}
                  className="w-full"
                />
              )}
              {copilot.sources.length > 0 && (
                <div className="text-[11px] text-slate-300">
                  Sources: {copilot.sources.join(", ")}
                </div>
              )}
              <p className="text-[10px] text-slate-400">{copilot.safety_notice}</p>
            </div>
          )}
        </div>
      )}

      {/* 6. ACTION DISPATCH PACK */}
      {tab === "action_pack" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Action Dispatch Pack (WhatsApp / Email / Shift Handover)
              </h3>
              <p className="text-xs text-slate-500">
                Generates 3 copy-ready drafts in EN/HI/KN via Mayura v1 + optional Bulbul shift
                handover voice note. Nothing is ever auto-sent.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                value={apMachine}
                onChange={(e) => setApMachine(e.target.value)}
                className="rounded border border-slate-300 px-2 py-1"
              >
                <option value="">All machines</option>
                {machines.map((m) => (
                  <option key={m.id} value={m.machine_code}>
                    {m.machine_code}
                  </option>
                ))}
              </select>
              <select
                value={apLang}
                onChange={(e) => setApLang(e.target.value as UiLang)}
                className="rounded border border-slate-300 px-2 py-1"
              >
                <option value="en-IN">English</option>
                <option value="hi-IN">हिन्दी (Hindi)</option>
                <option value="kn-IN">ಕನ್ನಡ (Kannada)</option>
              </select>
              <label className="flex items-center gap-1 text-slate-700">
                <input
                  type="checkbox"
                  checked={apAudio}
                  onChange={(e) => setApAudio(e.target.checked)}
                />
                Handover Audio
              </label>
              <button
                type="button"
                disabled={busy}
                onClick={handleBuildActionPack}
                className="rounded-lg bg-slate-900 px-3.5 py-1.5 font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {busy ? "Generating..." : "Generate Action Pack"}
              </button>
            </div>
          </div>

          {actionPack && (
            <div className="space-y-3">
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950">
                {actionPack.safety_notice}
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                {actionPack.messages.map((msg) => (
                  <div
                    key={msg.kind}
                    className="flex flex-col justify-between space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs"
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <strong className="text-slate-900">{msg.title}</strong>
                        <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                          {msg.translated_by}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500">{msg.channel_hint}</p>
                      <pre className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-white p-2.5 font-sans text-xs text-slate-800">
                        {msg.body_text}
                      </pre>
                    </div>
                    <div className="space-y-1.5">
                      {msg.source_refs.length > 0 && (
                        <div className="text-[10px] text-slate-500">
                          Sources: {msg.source_refs.join(", ")}
                        </div>
                      )}
                      <button
                        type="button"
                        onClick={() => handleCopyMessage(msg.kind, msg.body_text)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-semibold text-slate-800 hover:bg-slate-100"
                      >
                        {copiedKind === msg.kind ? "Copied!" : "Copy Draft"}
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              {actionPack.audio_base64 && (
                <div className="rounded-xl bg-slate-900 p-3 text-xs text-white">
                  <div className="mb-1 font-semibold text-emerald-400">
                    Spoken Shift Handover Note ({actionPack.language_code} · Bulbul v4-flash)
                  </div>
                  <audio
                    controls
                    src={`data:audio/${actionPack.audio_codec};base64,${actionPack.audio_base64}`}
                    className="w-full"
                  />
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
