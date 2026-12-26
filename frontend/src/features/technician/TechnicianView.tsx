import { useState } from "react";
import { SmartAssistStrip } from "../../components/SmartAssistStrip";
import { postWorkOrderAction } from "../../services/api";
import type { WorkOrderPublic } from "../../types/system";

interface TechnicianViewProps {
  token: string;
  workOrders: WorkOrderPublic[];
  onRefresh: () => Promise<void>;
}

export function TechnicianView({ token, workOrders, onRefresh }: TechnicianViewProps) {
  const [progressNotes, setProgressNotes] = useState<Record<string, string>>({});
  const [repairSummaries, setRepairSummaries] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function act(
    woId: string,
    action: "accept" | "progress" | "complete",
    body?: Record<string, unknown>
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
    <div className="space-y-4">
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

      {workOrders.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No maintenance tasks assigned to you right now.
        </div>
      ) : (
        workOrders.map((wo) => (
          <article
            key={wo.id}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  {wo.id} · {wo.machine_code ?? "Machine TBD"}
                </h3>
                <p className="text-xs text-slate-500">
                  {wo.reported_operating_status} · Priority: {wo.proposed_priority}
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
                {wo.status}
              </span>
            </div>

            <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
              <p>
                <strong>Reported Issue:</strong> {wo.transcript_corrected ?? wo.original_report_text}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                <strong>Symptoms:</strong> {wo.reported_symptoms.join(", ") || "Not specified"}
              </p>
            </div>

            <SmartAssistStrip token={token} workOrder={wo} defaultTranslateLang="kn-IN" />

            {wo.status === "ASSIGNED" && (
              <button
                type="button"
                onClick={() => act(wo.id, "accept")}
                className="w-full rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-800 sm:w-auto"
              >
                Accept Task & Start Work
              </button>
            )}

            {wo.status === "IN_PROGRESS" && (
              <div className="space-y-3 border-t border-slate-100 pt-3">
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    placeholder="Add progress update (e.g., Inspected bearing)"
                    value={progressNotes[wo.id] ?? ""}
                    onChange={(e) =>
                      setProgressNotes((p) => ({ ...p, [wo.id]: e.target.value }))
                    }
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    disabled={(progressNotes[wo.id] ?? "").trim().length < 2}
                    onClick={async () => {
                      await act(wo.id, "progress", { note: progressNotes[wo.id] });
                      setProgressNotes((p) => ({ ...p, [wo.id]: "" }));
                    }}
                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 disabled:opacity-50"
                  >
                    Log Update
                  </button>
                </div>

                <div className="space-y-2">
                  <textarea
                    rows={2}
                    placeholder="Work performed summary (required to request completion)"
                    value={repairSummaries[wo.id] ?? ""}
                    onChange={(e) =>
                      setRepairSummaries((p) => ({ ...p, [wo.id]: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    disabled={(repairSummaries[wo.id] ?? "").trim().length < 3}
                    onClick={() =>
                      act(wo.id, "complete", {
                        work_performed_summary: repairSummaries[wo.id],
                      })
                    }
                    className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                  >
                    Submit for Supervisor Verification
                  </button>
                </div>
              </div>
            )}
          </article>
        ))
      )}
    </div>
  );
}
