import { useEffect, useState } from "react";
import { MachineQRModal } from "../../components/MachineQRModal";
import { ShiftBriefingCard } from "../../components/ShiftBriefingCard";
import {
  createMachine,
  downloadMaintenanceCsv,
  listAuditEvents,
  updateMachineCostRate,
} from "../../services/api";
import type {
  AuditEventPublic,
  MachinePublic,
  OperationalSummary,
} from "../../types/system";
import { SarvamTestPanel } from "../operator/SarvamTestPanel";

interface AdminViewProps {
  token: string;
  machines: MachinePublic[];
  summary: OperationalSummary | null;
  sarvamConfigured: boolean | null;
  onRefresh: () => Promise<void>;
}

export function AdminView({
  token,
  machines,
  summary,
  sarvamConfigured,
  onRefresh,
}: AdminViewProps) {
  const [subTab, setSubTab] = useState<"overview" | "machines" | "audit" | "diagnostics">(
    "overview"
  );
  const [rateDrafts, setRateDrafts] = useState<Record<string, string>>({});
  const [audits, setAudits] = useState<AuditEventPublic[]>([]);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newZone, setNewZone] = useState("Bay B");
  const [newRate, setNewRate] = useState("");
  const [qrMachine, setQrMachine] = useState<MachinePublic | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (subTab === "audit") {
      listAuditEvents(token, 50)
        .then(setAudits)
        .catch(() => {});
    }
  }, [subTab, token]);

  async function saveRate(machineId: string) {
    setError(null);
    setNotice(null);
    const raw = (rateDrafts[machineId] ?? "").trim();
    const rate = raw === "" ? null : Number(raw);
    if (rate !== null && (Number.isNaN(rate) || rate < 0)) {
      setError("Enter a valid non-negative INR/hr rate.");
      return;
    }
    try {
      await updateMachineCostRate(token, machineId, rate);
      setNotice("Updated hourly downtime rate.");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  async function handleAddMachine() {
    setError(null);
    setNotice(null);
    try {
      await createMachine(token, {
        machine_code: newCode.trim(),
        name: newName.trim(),
        category: "Industrial Machine",
        location_zone: newZone.trim(),
        keyterms: [newCode.trim(), "spindle", "motor"],
        downtime_cost_per_hour_inr: newRate.trim() ? Number(newRate) : null,
      });
      setNewCode("");
      setNewName("");
      setNewRate("");
      setNotice("Machine registered.");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add machine");
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {[
          { id: "overview", label: "Cost Savings & Overview" },
          { id: "machines", label: `Machines & Rates (${machines.length})` },
          { id: "audit", label: "Audit Trail" },
          { id: "diagnostics", label: "AI Diagnostics" },
        ].map((tItem) => (
          <button
            key={tItem.id}
            type="button"
            onClick={() => setSubTab(tItem.id as typeof subTab)}
            className={`rounded-lg px-4 py-2 text-sm font-medium ${
              subTab === tItem.id
                ? "bg-slate-900 text-white"
                : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            {tItem.label}
          </button>
        ))}
      </div>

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

      {subTab === "overview" && summary && (
        <div className="space-y-4">
          <ShiftBriefingCard token={token} />
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">AI Cache Hit Rate</div>
              <div className="mt-1 text-2xl font-semibold text-slate-900">
                {summary.ai_usage.cache_hit_rate_percent}%
              </div>
              <div className="text-xs text-slate-500">
                {summary.ai_usage.total_cache_hits} cached / {summary.ai_usage.total_live_calls}{" "}
                live calls
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Duplicate Tickets Prevented</div>
              <div className="mt-1 text-2xl font-semibold text-emerald-700">
                {summary.duplicate_submissions_prevented}
              </div>
              <div className="text-xs text-slate-500">Idempotency protected</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Measured Downtime</div>
              <div className="mt-1 text-2xl font-semibold text-slate-900">
                {summary.total_measured_downtime_minutes} min
              </div>
              <div className="text-xs text-slate-500">Across {summary.total_work_orders} WOs</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">Est. Downtime Cost</div>
              <div className="mt-1 text-2xl font-semibold text-slate-900">
                {summary.estimated_downtime_cost_inr !== null
                  ? `₹${summary.estimated_downtime_cost_inr.toLocaleString("en-IN")}`
                  : "Rate not set"}
              </div>
              <div className="text-xs text-slate-500">
                {summary.machines_with_cost_rate}/{summary.total_machines} machines rated
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900">Repeat-Issue Machines</h3>
            {summary.repeat_issue_machines.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">No repeat-issue machines yet.</p>
            ) : (
              <ul className="mt-2 space-y-1 text-sm text-slate-700">
                {summary.repeat_issue_machines.map((rm) => (
                  <li key={rm.machine_id}>
                    <strong>{rm.machine_code}</strong>: {rm.work_order_count} work orders recorded
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-3 text-xs text-slate-500">{summary.note}</p>
          </div>
        </div>
      )}

      {subTab === "machines" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900">Add Machine</h3>
            <div className="mt-3 grid gap-2 sm:grid-cols-4">
              <input
                placeholder="Code (e.g., CNC-05)"
                value={newCode}
                onChange={(e) => setNewCode(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                placeholder="Name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                placeholder="Zone"
                value={newZone}
                onChange={(e) => setNewZone(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="flex gap-2">
                <input
                  type="number"
                  min={0}
                  placeholder="INR/hr"
                  value={newRate}
                  onChange={(e) => setNewRate(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="button"
                  disabled={!newCode.trim() || !newName.trim()}
                  onClick={handleAddMachine}
                  className="shrink-0 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  Add
                </button>
              </div>
            </div>
          </div>

          <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900">Configured Rates & Keyterms</h3>
            {machines.map((m) => (
              <div
                key={m.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm"
              >
                <div>
                  <strong>{m.machine_code}</strong> · {m.name} ({m.open_work_order_count} open /{" "}
                  {m.total_work_order_count} total)
                  <div className="text-xs text-slate-500">
                    Saaras keyterms: {m.keyterms.join(", ")}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={0}
                    placeholder={
                      m.downtime_cost_per_hour_inr != null
                        ? String(m.downtime_cost_per_hour_inr)
                        : "INR/hr"
                    }
                    value={rateDrafts[m.id] ?? ""}
                    onChange={(e) =>
                      setRateDrafts((p) => ({ ...p, [m.id]: e.target.value }))
                    }
                    className="w-28 rounded-lg border border-slate-300 px-2 py-1 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => saveRate(m.id)}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-medium hover:bg-slate-100"
                  >
                    Save Rate
                  </button>
                  <button
                    type="button"
                    onClick={() => setQrMachine(m)}
                    className="rounded-lg bg-slate-900 px-3 py-1 text-xs font-medium text-white hover:bg-slate-800"
                  >
                    Print QR
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      downloadMaintenanceCsv(token, m.id).catch((err) =>
                        setError(err instanceof Error ? err.message : "CSV export failed")
                      )
                    }
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-medium hover:bg-slate-100"
                  >
                    CSV
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {subTab === "audit" && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-4 py-2 font-semibold">Event</th>
                <th className="px-4 py-2 font-semibold">Role</th>
                <th className="px-4 py-2 font-semibold">Entity</th>
                <th className="px-4 py-2 font-semibold">Time (UTC)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {audits.map((ev) => (
                <tr key={ev.id}>
                  <td className="px-4 py-2 font-medium text-slate-900">{ev.event_type}</td>
                  <td className="px-4 py-2">{ev.actor_role}</td>
                  <td className="px-4 py-2">
                    {ev.entity_type}:{ev.entity_id}
                  </td>
                  <td className="px-4 py-2">{new Date(ev.timestamp).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subTab === "diagnostics" && <SarvamTestPanel configured={sarvamConfigured} />}
      {qrMachine && (
        <MachineQRModal machine={qrMachine} onClose={() => setQrMachine(null)} />
      )}
    </div>
  );
}
