import { useCallback, useEffect, useState } from "react";
import { VoiceRecorder } from "../../components/VoiceRecorder";
import {
  addRecoveryBlocker,
  createInspectionFromObservation,
  createObservation,
  createQualityHold,
  createRecoveryRecord,
  getUnifiedOpsReport,
  investigateKnowledge,
  listObservations,
  listQualityHolds,
  listRecoveryRecords,
  releaseQualityHold,
  resumeRecoveryProduction,
  transcribeAudio,
  updateQualityHoldDocs,
  updateRecoveryBlocker,
} from "../../services/api";
import type {
  KnowledgeInvestigateResponse,
  MachinePublic,
  OperationalWarningsResponse,
  ProductionRecoveryRecord,
  QualityHoldRecord,
  UnifiedOpsReport,
  WorkOrderPublic,
} from "../../types/system";
import type { UiLang } from "../../utils/i18n";

interface OpsRecoveryHubProps {
  token: string;
  machines: MachinePublic[];
  workOrders: WorkOrderPublic[];
  lang: UiLang;
  operatorOnly?: boolean;
  onRefresh?: () => Promise<void>;
}

export function OpsRecoveryHub({
  token,
  machines,
  workOrders,
  lang,
  operatorOnly = false,
  onRefresh,
}: OpsRecoveryHubProps) {
  const [tab, setTab] = useState<"recovery" | "quality" | "unified" | "knowledge" | "warnings">(
    operatorOnly ? "warnings" : "recovery"
  );
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // 1. Recovery Coordinator
  const [recoveries, setRecoveries] = useState<ProductionRecoveryRecord[]>([]);
  const [rWoId, setRWoId] = useState(workOrders[0]?.id ?? "");
  const [rJobs, setRJobs] = useState("PO-2026-104");
  const [bCat, setBCat] = useState<"MATERIAL" | "TOOLING" | "INSPECTION" | "OPERATOR" | "APPROVAL">(
    "MATERIAL"
  );
  const [bDesc, setBDesc] = useState("");
  const [bOwner, setBOwner] = useState("Stores Lead");

  // 2. Quality Hold & Release
  const [holds, setHolds] = useState<QualityHoldRecord[]>([]);
  const [qJob, setQJob] = useState("PO-2026-104");
  const [qProd, setQProd] = useState("Auto Shaft Flange");
  const [qReason, setQReason] = useState("Awaiting final dimension check");
  const [qInsp, setQInsp] = useState("100");
  const [qAcc, setQAcc] = useState("96");
  const [qRew, setQRew] = useState("3");
  const [qRej, setQRej] = useState("1");

  // 3. Unified Ops Report
  const [plannedMin, setPlannedMin] = useState("480");
  const [unified, setUnified] = useState<UnifiedOpsReport | null>(null);

  // 4. Knowledge Investigator
  const [kQuery, setKQuery] = useState("spindle bearing vibration");
  const [kRes, setKRes] = useState<KnowledgeInvestigateResponse | null>(null);

  // 5. Operator Pre-Breakdown Warnings
  const [obsData, setObsData] = useState<OperationalWarningsResponse | null>(null);
  const [oMachineId, setOMachineId] = useState(machines[0]?.id ?? "");
  const [oType, setOType] = useState<
    "SOUND" | "VIBRATION" | "TEMPERATURE" | "PERFORMANCE" | "LEAK" | "OTHER"
  >("SOUND");
  const [oSev, setOSev] = useState<"LOW" | "MEDIUM" | "HIGH">("MEDIUM");
  const [oText, setOText] = useState("");
  const [oMode, setOMode] = useState<"TEXT" | "VOICE">("TEXT");

  const loadAll = useCallback(async () => {
    try {
      setObsData(await listObservations(token));
      if (!operatorOnly) {
        const [r, q, u] = await Promise.all([
          listRecoveryRecords(token),
          listQualityHolds(token),
          getUnifiedOpsReport(token, Number(plannedMin) || 480),
        ]);
        setRecoveries(r);
        setHolds(q);
        setUnified(u);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load recovery intelligence");
    }
  }, [token, operatorOnly, plannedMin]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleCreateRecovery() {
    if (!rWoId) return;
    setError(null);
    setNotice(null);
    try {
      await createRecoveryRecord(token, {
        work_order_id: rWoId,
        affected_job_codes: rJobs
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setNotice("Recovery tracker created.");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create recovery tracker");
    }
  }

  async function handleAddBlocker(recId: string) {
    if (!bDesc.trim()) return;
    setError(null);
    try {
      await addRecoveryBlocker(token, recId, {
        category: bCat,
        description: bDesc.trim(),
        owner_name: bOwner.trim() || "Supervisor",
      });
      setBDesc("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to add blocker");
    }
  }

  async function handleCreateHold() {
    setError(null);
    try {
      await createQualityHold(token, {
        job_code: qJob.trim(),
        product_name: qProd.trim(),
        hold_reason: qReason.trim(),
        inspected_qty: Number(qInsp) || 0,
        accepted_qty: Number(qAcc) || 0,
        rework_qty: Number(qRew) || 0,
        rejected_qty: Number(qRej) || 0,
      });
      setNotice("Quality hold created.");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create quality hold");
    }
  }

  async function handleToggleDoc(hold: QualityHoldRecord, idx: number) {
    setError(null);
    const nextDocs = hold.docs.map((d, i) =>
      i === idx ? { ...d, completed: !d.completed } : d
    );
    try {
      await updateQualityHoldDocs(token, hold.id, nextDocs);
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to update doc checklist");
    }
  }

  async function handleInvestigate() {
    setBusy(true);
    setError(null);
    try {
      setKRes(await investigateKnowledge(token, kQuery.trim(), undefined, lang));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Investigation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleVoiceObservation(file: File) {
    setBusy(true);
    setError(null);
    try {
      const stt = await transcribeAudio(
        token,
        file,
        "codemix",
        machines.map((m) => m.machine_code).join(", ")
      );
      setOText(stt.transcript);
      setOMode("VOICE");
      setNotice("Voice transcribed. Review and tap Log Observation.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Voice transcription failed — type manually.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLogObservation() {
    if (!oMachineId || oText.trim().length < 3) return;
    setError(null);
    try {
      await createObservation(token, {
        machine_id: oMachineId,
        observation_type: oType,
        symptom_text: oText.trim(),
        input_mode: oMode,
        language_code: lang,
        perceived_severity: oSev,
      });
      setOText("");
      setOMode("TEXT");
      setNotice("Pre-breakdown observation recorded.");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to log observation");
    }
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-900 p-4 text-white">
        <div>
          <h2 className="text-base font-bold">
            {operatorOnly
              ? "Pre-Breakdown Warning Log"
              : "Production Recovery, Quality & Warnings"}
          </h2>
          <p className="text-xs text-slate-300">
            {operatorOnly
              ? "Report unusual sounds, vibration, heat, or performance changes before a failure."
              : "Recovery Blockers · Quality Release Gates · Unified Ops · Knowledge · Warnings"}
          </p>
        </div>
        {!operatorOnly && (
          <div className="flex flex-wrap gap-1.5">
            {[
              { id: "recovery", label: "1. Recovery Coordinator" },
              { id: "quality", label: "2. Quality Holds" },
              { id: "unified", label: "3. Unified Ops" },
              { id: "knowledge", label: "4. Knowledge" },
              { id: "warnings", label: "5. Operator Warnings" },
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
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">
          {notice}
        </div>
      )}

      {/* 1. PRODUCTION RECOVERY COORDINATOR */}
      {tab === "recovery" && !operatorOnly && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Production Recovery Coordinator (Repair ≠ Production Resumed)
            </h3>
            <p className="text-xs text-slate-500">
              Track post-repair blockers (material, tooling, inspection, operator, approval) and
              total breakdown-to-production-recovery time.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <select
              value={rWoId}
              onChange={(e) => setRWoId(e.target.value)}
              className="rounded border border-slate-300 px-2.5 py-1.5"
            >
              <option value="">Select work order</option>
              {workOrders.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.id} · {w.machine_code ?? "TBD"} ({w.status})
                </option>
              ))}
            </select>
            <input
              value={rJobs}
              onChange={(e) => setRJobs(e.target.value)}
              placeholder="Affected jobs (comma-separated)"
              className="flex-1 rounded border border-slate-300 px-2.5 py-1.5"
            />
            <button
              type="button"
              disabled={!rWoId}
              onClick={handleCreateRecovery}
              className="rounded bg-slate-900 px-3.5 py-1.5 font-semibold text-white disabled:opacity-50"
            >
              Start Recovery Tracker
            </button>
          </div>

          {recoveries.length === 0 ? (
            <p className="text-xs text-slate-500">
              No recovery trackers yet. Link a breakdown work order above to track post-repair
              blockers and actual production resumption.
            </p>
          ) : (
            recoveries.map((rec) => (
              <div
                key={rec.id}
                className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <strong className="text-sm text-slate-900">
                      {rec.id} · {rec.work_order_id} ({rec.machine_code ?? "TBD"})
                    </strong>
                    <div className="text-slate-600">
                      Jobs: {rec.affected_job_codes.join(", ") || "none"} · Repair:{" "}
                      {rec.repair_duration_minutes ?? "—"}m · Post-repair delay:{" "}
                      {rec.post_repair_recovery_delay_minutes ?? "—"}m · Total recovery:{" "}
                      {rec.total_breakdown_to_recovery_minutes ?? "—"}m
                    </div>
                  </div>
                  <span className="rounded-full bg-white px-2.5 py-0.5 font-bold text-slate-800">
                    {rec.status}
                  </span>
                </div>

                {rec.blockers.map((b) => (
                  <div
                    key={b.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2"
                  >
                    <div>
                      <strong>{b.category}</strong>: {b.description} · Owner: {b.owner_name}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        updateRecoveryBlocker(
                          token,
                          rec.id,
                          b.id,
                          b.status === "OPEN" ? "RESOLVED" : "OPEN",
                          b.status === "OPEN" ? "Cleared by supervisor" : ""
                        ).then(loadAll)
                      }
                      className={`rounded px-2.5 py-1 font-semibold ${
                        b.status === "OPEN"
                          ? "bg-amber-100 text-amber-900"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      {b.status === "OPEN" ? "Mark Resolved" : "RESOLVED"}
                    </button>
                  </div>
                ))}

                {rec.status !== "PRODUCTION_RESUMED" && (
                  <div className="flex flex-wrap gap-2">
                    <select
                      value={bCat}
                      onChange={(e) => setBCat(e.target.value as typeof bCat)}
                      className="rounded border border-slate-300 bg-white px-2 py-1"
                    >
                      <option value="MATERIAL">MATERIAL</option>
                      <option value="TOOLING">TOOLING</option>
                      <option value="INSPECTION">INSPECTION</option>
                      <option value="OPERATOR">OPERATOR</option>
                      <option value="APPROVAL">APPROVAL</option>
                    </select>
                    <input
                      value={bDesc}
                      onChange={(e) => setBDesc(e.target.value)}
                      placeholder="Blocker description"
                      className="flex-1 rounded border border-slate-300 bg-white px-2 py-1"
                    />
                    <input
                      value={bOwner}
                      onChange={(e) => setBOwner(e.target.value)}
                      placeholder="Owner"
                      className="w-32 rounded border border-slate-300 bg-white px-2 py-1"
                    />
                    <button
                      type="button"
                      onClick={() => handleAddBlocker(rec.id)}
                      className="rounded border border-slate-300 bg-white px-3 py-1 font-semibold hover:bg-slate-100"
                    >
                      Add Blocker
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        resumeRecoveryProduction(token, rec.id, "Production resumed")
                          .then(loadAll)
                          .catch((e) => setError(e instanceof Error ? e.message : "Blocked"))
                      }
                      className="rounded bg-emerald-700 px-3 py-1 font-semibold text-white hover:bg-emerald-800"
                    >
                      Mark Production Resumed
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* 2. QUALITY HOLD & RELEASE */}
      {tab === "quality" && !operatorOnly && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Quality Hold & Release Intelligence
            </h3>
            <p className="text-xs text-slate-500">
              Release is blocked until all required inspection docs are complete and authorized
              personnel approve.
            </p>
          </div>

          <div className="grid gap-2 text-xs sm:grid-cols-6">
            <input
              value={qJob}
              onChange={(e) => setQJob(e.target.value)}
              placeholder="Job Code"
              className="rounded border border-slate-300 px-2 py-1.5"
            />
            <input
              value={qProd}
              onChange={(e) => setQProd(e.target.value)}
              placeholder="Product"
              className="rounded border border-slate-300 px-2 py-1.5"
            />
            <input
              value={qReason}
              onChange={(e) => setQReason(e.target.value)}
              placeholder="Hold reason"
              className="rounded border border-slate-300 px-2 py-1.5 sm:col-span-2"
            />
            <div className="flex gap-1">
              <input
                type="number"
                value={qInsp}
                onChange={(e) => setQInsp(e.target.value)}
                title="Inspected"
                className="w-1/4 rounded border border-slate-300 px-1 py-1.5"
              />
              <input
                type="number"
                value={qAcc}
                onChange={(e) => setQAcc(e.target.value)}
                title="Accepted"
                className="w-1/4 rounded border border-slate-300 px-1 py-1.5"
              />
              <input
                type="number"
                value={qRew}
                onChange={(e) => setQRew(e.target.value)}
                title="Rework"
                className="w-1/4 rounded border border-slate-300 px-1 py-1.5"
              />
              <input
                type="number"
                value={qRej}
                onChange={(e) => setQRej(e.target.value)}
                title="Rejected"
                className="w-1/4 rounded border border-slate-300 px-1 py-1.5"
              />
            </div>
            <button
              type="button"
              onClick={handleCreateHold}
              className="rounded bg-slate-900 px-3 py-1.5 font-semibold text-white"
            >
              Add Hold
            </button>
          </div>

          {holds.map((h) => (
            <div
              key={h.id}
              className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <strong className="text-sm text-slate-900">
                    {h.id} · {h.job_code} ({h.product_name})
                  </strong>
                  <div className="text-slate-600">
                    {h.hold_reason} · Inspected {h.inspected_qty} (Accept {h.accepted_qty}, Rework{" "}
                    {h.rework_qty}, Reject {h.rejected_qty})
                  </div>
                </div>
                <span className="rounded-full bg-white px-2.5 py-0.5 font-bold text-slate-800">
                  {h.status}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {h.docs.map((d, idx) => (
                  <button
                    key={d.doc_name}
                    type="button"
                    disabled={h.status === "RELEASED"}
                    onClick={() => handleToggleDoc(h, idx)}
                    className={`rounded-lg border px-2.5 py-1 font-medium ${
                      d.completed
                        ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                        : "border-amber-300 bg-amber-50 text-amber-900"
                    }`}
                  >
                    {d.completed ? "✓" : "○"} {d.doc_name}
                  </button>
                ))}
              </div>
              {h.status !== "RELEASED" && (
                <button
                  type="button"
                  onClick={() =>
                    releaseQualityHold(token, h.id, "Docs verified & approved for dispatch")
                      .then(loadAll)
                      .catch((e) => setError(e instanceof Error ? e.message : "Release blocked"))
                  }
                  className="rounded bg-emerald-700 px-3 py-1 font-semibold text-white hover:bg-emerald-800"
                >
                  Approve & Release Batch
                </button>
              )}
              {h.released_by && (
                <div className="text-emerald-800">
                  Released by {h.released_by}: {h.release_notes}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* 3. UNIFIED FACTORY OPS REPORT */}
      {tab === "unified" && !operatorOnly && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Unified Factory Operations Intelligence
              </h3>
              <p className="text-xs text-slate-500">
                Connects machine availability, open recovery blockers, quality holds, stoppage
                categories, and planned vs. actual production minutes.
              </p>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <input
                type="number"
                value={plannedMin}
                onChange={(e) => setPlannedMin(e.target.value)}
                className="w-24 rounded border border-slate-300 px-2 py-1"
              />
              <span>planned min</span>
              <button
                type="button"
                onClick={loadAll}
                className="rounded border border-slate-300 px-3 py-1 font-medium"
              >
                Refresh
              </button>
            </div>
          </div>

          {unified && (
            <div className="space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {unified.machines.map((m) => (
                  <div
                    key={m.machine_id}
                    className="space-y-1 rounded-xl border border-slate-200 bg-slate-50 p-3"
                  >
                    <div className="flex items-center justify-between">
                      <strong className="text-slate-900">{m.machine_code}</strong>
                      <span className="rounded bg-white px-2 py-0.5 text-[10px] font-bold">
                        {m.availability_status}
                      </span>
                    </div>
                    <div className="text-slate-600">
                      Availability: <strong>{m.availability_percent ?? "—"}%</strong> (
                      {m.actual_available_minutes}/{m.planned_minutes}m)
                    </div>
                    <div className="text-slate-500">
                      WOs: {m.open_work_orders} · Blockers: {m.active_recovery_blockers} · Holds:{" "}
                      {m.active_quality_holds}
                    </div>
                  </div>
                ))}
              </div>
              <ul className="list-disc space-y-0.5 pl-4 text-slate-700">
                {unified.evidence_summary.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
              <p className="text-[11px] text-slate-500">{unified.note}</p>
            </div>
          )}
        </div>
      )}

      {/* 4. FACTORY KNOWLEDGE INTELLIGENCE */}
      {tab === "knowledge" && !operatorOnly && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Factory Knowledge Intelligence
            </h3>
            <p className="text-xs text-slate-500">
              Search breakdowns by symptom, retrieve previous corrective actions, manual references,
              and evidence-backed investigation summaries.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              value={kQuery}
              onChange={(e) => setKQuery(e.target.value)}
              placeholder="Symptom query (e.g. spindle bearing vibration)"
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={busy || kQuery.trim().length < 2}
              onClick={handleInvestigate}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
            >
              {busy ? "Investigating..." : "Investigate"}
            </button>
          </div>
          {kRes && (
            <div className="space-y-2 text-xs">
              <div className="rounded-xl bg-slate-900 p-4 text-white">
                <div className="text-[11px] font-semibold text-emerald-400">
                  {kRes.llm_model} · {kRes.repeated_failure_count} matching breakdown(s)
                </div>
                <p className="mt-1 text-sm">{kRes.investigation_summary}</p>
                {kRes.evidence_ids.length > 0 && (
                  <div className="mt-1 text-[11px] text-slate-300">
                    Sources: {kRes.evidence_ids.join(", ")}
                  </div>
                )}
              </div>
              <p className="text-[11px] text-slate-500">{kRes.note}</p>
            </div>
          )}
        </div>
      )}

      {/* 5. OPERATIONAL WARNING INTELLIGENCE */}
      {tab === "warnings" && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          {obsData && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950">
              {obsData.methodology_note}
            </div>
          )}

          <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
            <div className="grid gap-2 sm:grid-cols-3">
              <select
                value={oMachineId}
                onChange={(e) => setOMachineId(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1.5"
              >
                {machines.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.machine_code}
                  </option>
                ))}
              </select>
              <select
                value={oType}
                onChange={(e) => setOType(e.target.value as typeof oType)}
                className="rounded border border-slate-300 bg-white px-2 py-1.5"
              >
                <option value="SOUND">Unusual Sound</option>
                <option value="VIBRATION">Vibration</option>
                <option value="TEMPERATURE">High Temperature</option>
                <option value="PERFORMANCE">Performance Change</option>
                <option value="LEAK">Leak</option>
                <option value="OTHER">Other</option>
              </select>
              <select
                value={oSev}
                onChange={(e) => setOSev(e.target.value as typeof oSev)}
                className="rounded border border-slate-300 bg-white px-2 py-1.5"
              >
                <option value="LOW">LOW</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="HIGH">HIGH</option>
              </select>
            </div>
            <VoiceRecorder lang={lang} busy={busy} onAudioReady={handleVoiceObservation} />
            <div className="flex flex-wrap gap-2">
              <input
                value={oText}
                onChange={(e) => setOText(e.target.value)}
                placeholder="Describe unusual sound, vibration, heat, or change..."
                className="flex-1 rounded border border-slate-300 bg-white px-3 py-2 text-sm"
              />
              <button
                type="button"
                disabled={oText.trim().length < 3}
                onClick={handleLogObservation}
                className="rounded-lg bg-slate-900 px-4 py-2 font-semibold text-white disabled:opacity-50"
              >
                Log Observation
              </button>
            </div>
          </div>

          {obsData && obsData.observations.length > 0 && (
            <div className="space-y-2 text-xs">
              {obsData.observations.map((o) => (
                <div
                  key={o.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3"
                >
                  <div>
                    <strong className="text-slate-900">
                      {o.machine_code} · {o.observation_type} ({o.perceived_severity})
                    </strong>
                    {o.pattern_alert && (
                      <span className="ml-2 rounded bg-amber-200 px-1.5 py-0.5 text-[10px] font-bold text-amber-950">
                        REPEAT ({o.pattern_count_on_machine}x)
                      </span>
                    )}
                    <div className="text-slate-700">{o.symptom_text}</div>
                    {o.related_historical_wo_ids.length > 0 && (
                      <div className="text-[11px] text-slate-500">
                        Historical match: {o.related_historical_wo_ids.join(", ")}
                      </div>
                    )}
                  </div>
                  {!operatorOnly &&
                    (o.linked_work_order_id ? (
                      <span className="rounded bg-emerald-100 px-2.5 py-1 font-semibold text-emerald-800">
                        Inspection: {o.linked_work_order_id}
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={async () => {
                          await createInspectionFromObservation(token, o.id);
                          setNotice(`Created inspection request from ${o.id}.`);
                          await loadAll();
                          if (onRefresh) await onRefresh();
                        }}
                        className="rounded bg-slate-900 px-3 py-1 font-semibold text-white hover:bg-slate-800"
                      >
                        Create Inspection Request
                      </button>
                    ))}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
