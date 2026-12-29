import { useState } from "react";
import { ShiftBriefingCard } from "../../components/ShiftBriefingCard";
import { SmartAssistStrip } from "../../components/SmartAssistStrip";
import { ManufacturingIntelHub } from "../manufacturing-intel/ManufacturingIntelHub";
import { OpsRecoveryHub } from "../ops-recovery/OpsRecoveryHub";
import { postWorkOrderAction } from "../../services/api";
import type {
  MachinePublic,
  OperationalSummary,
  UserPublic,
  WorkOrderPublic,
} from "../../types/system";
import type { UiLang } from "../../utils/i18n";

interface SupervisorViewProps {
  token: string;
  lang: UiLang;
  machines: MachinePublic[];
  technicians: UserPublic[];
  workOrders: WorkOrderPublic[];
  summary: OperationalSummary | null;
  onRefresh: () => Promise<void>;
}

export function SupervisorView({
  token,
  lang,
  machines,
  technicians,
  workOrders,
  summary,
  onRefresh,
}: SupervisorViewProps) {
  const [tab, setTab] = useState<"queue" | "verify" | "all" | "intel" | "recovery">("queue");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [selectedTech, setSelectedTech] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const pendingApproval = workOrders.filter((w) => w.status === "PENDING_APPROVAL");
  const approvedReady = workOrders.filter((w) => w.status === "APPROVED");
  const pendingVerify = workOrders.filter((w) => w.status === "PENDING_VERIFICATION");

  const visible =
    tab === "queue"
      ? [...pendingApproval, ...approvedReady]
      : tab === "verify"
        ? pendingVerify
        : workOrders;

  async function act(
    woId: string,
    action: "review" | "assign" | "verify",
    body: Record<string, unknown>
  ) {
    setError(null);
    setNotice(null);
    try {
      const updated = await postWorkOrderAction(token, woId, action, body);
      setNotice(`${updated.id} → ${updated.status}`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  return (
    <div className="space-y-5">
      {summary && (
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs text-slate-500">Pending Approval</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900">
              {pendingApproval.length}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs text-slate-500">Awaiting Verification</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900">{pendingVerify.length}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs text-slate-500">Duplicates Prevented</div>
            <div className="mt-1 text-2xl font-semibold text-emerald-700">
              {summary.duplicate_submissions_prevented}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs text-slate-500">AI Cache Hit Rate</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900">
              {summary.ai_usage.cache_hit_rate_percent}%
            </div>
          </div>
        </div>
      )}

      <ShiftBriefingCard token={token} />

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {[
          { id: "queue", label: `Approval & Dispatch (${pendingApproval.length + approvedReady.length})` },
          { id: "verify", label: `Verify Completion (${pendingVerify.length})` },
          { id: "all", label: `All History (${workOrders.length})` },
          { id: "recovery", label: "Recovery & Quality" },
          { id: "intel", label: "Intelligence Hub (6 Tools)" },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id as "queue" | "verify" | "all" | "intel" | "recovery")}
            className={`rounded-lg px-4 py-2 text-sm font-medium ${
              tab === item.id
                ? "bg-slate-900 text-white"
                : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "recovery" ? (
        <OpsRecoveryHub
          token={token}
          machines={machines}
          workOrders={workOrders}
          lang={lang}
          onRefresh={onRefresh}
        />
      ) : tab === "intel" ? (
        <ManufacturingIntelHub token={token} machines={machines} lang={lang} />
      ) : visible.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No work orders in this queue.
        </div>
      ) : (
        <div className="space-y-4">
          {visible.map((wo) => {
            const noteText = notes[wo.id] ?? "";
            const chosenTech = selectedTech[wo.id] ?? technicians[0]?.id ?? "";
            return (
              <article
                key={wo.id}
                className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-slate-900">
                      {wo.id} · {wo.machine_code ?? "Unassigned Machine"}
                    </h3>
                    <p className="text-xs text-slate-500">
                      Reported by {wo.reporter_name} · Priority: {wo.proposed_priority} ·{" "}
                      {wo.reported_operating_status}
                    </p>
                  </div>
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
                    {wo.status}
                  </span>
                </div>

                {wo.duplicate_open_work_order_ids.length > 0 && (
                  <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950">
                    <strong>Duplicate dispatch warning:</strong> Open ticket(s) on same machine:{" "}
                    {wo.duplicate_open_work_order_ids.join(", ")}
                  </div>
                )}
                {wo.recent_machine_history_count > 0 && (
                  <div className="rounded-lg bg-slate-50 px-3 py-1.5 text-xs text-slate-600">
                    Repeat-fault alert: {wo.recent_machine_history_count} other ticket(s) exist for{" "}
                    {wo.machine_code}.
                  </div>
                )}

                <div className="grid gap-3 md:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Original Operator Report
                    </div>
                    <p className="mt-1 text-slate-900">{wo.original_report_text}</p>
                    {wo.transcript_corrected && (
                      <p className="mt-2 border-t border-slate-200 pt-2 text-xs text-slate-700">
                        <strong>Operator Correction:</strong> {wo.transcript_corrected}
                      </p>
                    )}
                  </div>

                  <div className="rounded-lg border border-indigo-200 bg-indigo-50/60 p-3 text-xs text-slate-800">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-indigo-700">
                      Structured Details
                    </div>
                    <p className="mt-1">
                      <strong>Symptoms:</strong> {wo.reported_symptoms.join(", ") || "None"}
                    </p>
                    {wo.prism_classification && (
                      <p className="mt-1">
                        <strong>Prism Triage:</strong> {wo.prism_classification.incident_type.choice} (
                        {(wo.prism_classification.incident_type.confidence * 100).toFixed(0)}%) →{" "}
                        {wo.prism_classification.review_queue.choice}
                      </p>
                    )}
                    <p className="mt-1">
                      <strong>Technician:</strong> {wo.assigned_technician_name ?? "Unassigned"}
                    </p>
                    {wo.work_performed_summary && (
                      <p className="mt-1">
                        <strong>Work Performed:</strong> {wo.work_performed_summary}
                      </p>
                    )}
                    {wo.downtime.total_downtime_minutes !== null && (
                      <p className="mt-1">
                        <strong>Downtime:</strong> {wo.downtime.total_downtime_minutes} min
                        {wo.downtime.estimated_downtime_cost_inr !== null
                          ? ` · Est. ₹${wo.downtime.estimated_downtime_cost_inr}`
                          : ""}
                      </p>
                    )}
                  </div>
                </div>

                <SmartAssistStrip token={token} workOrder={wo} defaultTranslateLang="en-IN" />

                {(wo.status === "PENDING_APPROVAL" ||
                  wo.status === "APPROVED" ||
                  wo.status === "PENDING_VERIFICATION") && (
                  <div className="space-y-2 border-t border-slate-100 pt-3">
                    <input
                      type="text"
                      placeholder="Supervisor note / reason / clarification question"
                      value={noteText}
                      onChange={(e) => setNotes((p) => ({ ...p, [wo.id]: e.target.value }))}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      {wo.status === "PENDING_APPROVAL" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              act(wo.id, "review", {
                                decision: "APPROVE",
                                reason: noteText || "Approved for dispatch",
                              })
                            }
                            className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              act(wo.id, "review", {
                                decision: "REQUEST_CLARIFICATION",
                                reason: noteText || "Please clarify breakdown details",
                                clarification_questions: [
                                  noteText || "Please confirm machine condition and symptom.",
                                ],
                              })
                            }
                            className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900"
                          >
                            Request Clarification
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              act(wo.id, "review", {
                                decision: "REJECT",
                                reason: noteText || "Rejected by supervisor",
                              })
                            }
                            className="rounded-lg border border-red-300 px-3 py-2 text-xs font-semibold text-red-700"
                          >
                            Reject
                          </button>
                        </>
                      )}

                      {wo.status === "APPROVED" && technicians.length > 0 && (
                        <>
                          <select
                            value={chosenTech}
                            onChange={(e) =>
                              setSelectedTech((p) => ({ ...p, [wo.id]: e.target.value }))
                            }
                            className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                          >
                            {technicians.map((tech) => (
                              <option key={tech.id} value={tech.id}>
                                {tech.full_name}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={() =>
                              act(wo.id, "assign", {
                                technician_id: chosenTech,
                                reason: noteText || "Dispatched by supervisor",
                              })
                            }
                            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
                          >
                            Assign Technician
                          </button>
                        </>
                      )}

                      {wo.status === "PENDING_VERIFICATION" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              act(wo.id, "verify", {
                                decision: "CLOSE",
                                verification_notes: noteText || "Verified repair and closed",
                              })
                            }
                            className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white"
                          >
                            Verify & Close
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              act(wo.id, "verify", {
                                decision: "SEND_BACK",
                                verification_notes: noteText || "Needs additional repair check",
                              })
                            }
                            className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900"
                          >
                            Send Back to Technician
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
