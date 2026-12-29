import { useCallback, useEffect, useState } from "react";
import { AdminView } from "../features/admin/AdminView";
import { OperatorView } from "../features/operator/OperatorView";
import { SupervisorView } from "../features/supervisor/SupervisorView";
import { TechnicianView } from "../features/technician/TechnicianView";
import {
  getOperationalSummary,
  getReadinessStatus,
  getSystemStatus,
  listDemoUsers,
  listMachines,
  listTechnicians,
  listWorkOrders,
  login,
} from "../services/api";
import type {
  MachinePublic,
  OperationalSummary,
  ReadinessStatus,
  SystemStatus,
  UserPublic,
  WorkOrderPublic,
} from "../types/system";
import { LANG_OPTIONS, t, type UiLang } from "../utils/i18n";

const DEMO_PASSWORD = "factorypilot-demo";

const ROLE_DESCRIPTIONS: Record<string, string> = {
  OPERATOR: "Tap mic to report machine breakdowns in English, Hindi, or Kannada.",
  SUPERVISOR: "Review AI vs original report, spot duplicate tickets, approve, dispatch & verify.",
  TECHNICIAN: "Accept assigned jobs, log progress notes, submit completed repairs.",
  FACTORY_ADMIN: "Configure machine downtime rates, view AI cache savings, audit trail & diagnostics.",
};

export function App() {
  const [lang, setLang] = useState<UiLang>("en-IN");
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [readiness, setReadiness] = useState<ReadinessStatus | null>(null);
  const [demoUsers, setDemoUsers] = useState<UserPublic[]>([]);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [machines, setMachines] = useState<MachinePublic[]>([]);
  const [technicians, setTechnicians] = useState<UserPublic[]>([]);
  const [workOrders, setWorkOrders] = useState<WorkOrderPublic[]>([]);
  const [summary, setSummary] = useState<OperationalSummary | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [qrMachineCode] = useState<string | null>(() => {
    const code = new URLSearchParams(window.location.search).get("machine");
    return code ? code.trim().toUpperCase() : null;
  });

  useEffect(() => {
    Promise.all([getSystemStatus(), getReadinessStatus(), listDemoUsers()])
      .then(([sys, ready, users]) => {
        setStatus(sys);
        setReadiness(ready);
        setDemoUsers(users);
      })
      .catch((err: unknown) => {
        setBootError(err instanceof Error ? err.message : "Backend unreachable");
      });
  }, []);

  const refresh = useCallback(async () => {
    if (!token || !user) return;
    const [mList, tList, woList] = await Promise.all([
      listMachines(token),
      listTechnicians(token),
      listWorkOrders(token),
    ]);
    setMachines(mList);
    setTechnicians(tList);
    setWorkOrders(woList);
    if (user.role === "SUPERVISOR" || user.role === "FACTORY_ADMIN") {
      setSummary(await getOperationalSummary(token));
    } else {
      setSummary(null);
    }
  }, [token, user]);

  useEffect(() => {
    if (token && user) {
      refresh().catch(() => {});
    }
  }, [token, user, refresh]);

  async function handleSelectRole(email: string) {
    setBootError(null);
    try {
      const res = await login(email, DEMO_PASSWORD);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err) {
      setBootError(err instanceof Error ? err.message : "Login failed");
    }
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-sm font-bold text-emerald-400">
              FP
            </div>
            <div>
              <h1 className="text-base font-bold leading-tight text-slate-900">
                FactoryPilot AI
              </h1>
              <p className="text-xs text-slate-500">{t(lang, "tagline")}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                readiness?.status === "ready"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  readiness?.status === "ready" ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              {status?.sarvam_configured ? "Sarvam Live" : readiness ? "Manual Mode" : "Connecting"}
            </span>

            <div className="flex rounded-lg border border-slate-200 bg-slate-50 p-0.5">
              {LANG_OPTIONS.map((opt) => (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => setLang(opt.code)}
                  className={`rounded-md px-2 py-1 text-xs font-medium ${
                    lang === opt.code ? "bg-slate-900 text-white" : "text-slate-600"
                  }`}
                >
                  {opt.short}
                </button>
              ))}
            </div>

            {user && (
              <button
                type="button"
                onClick={() => {
                  setToken(null);
                  setUser(null);
                  setSummary(null);
                }}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {t(lang, "signOut")}
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
        {bootError && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {bootError}
          </div>
        )}

        {!user || !token ? (
          <section className="space-y-6 py-4">
            {qrMachineCode && (
              <div className="mx-auto flex max-w-xl flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-slate-900 bg-emerald-50 p-4">
                <div>
                  <div className="text-xs font-bold uppercase tracking-wide text-emerald-800">
                    Machine QR Detected
                  </div>
                  <div className="text-lg font-bold text-slate-900">{qrMachineCode}</div>
                </div>
                <button
                  type="button"
                  onClick={() => handleSelectRole("operator@demo.factory")}
                  className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
                >
                  Start Voice Report
                </button>
              </div>
            )}
            <div className="text-center">
              <h2 className="text-2xl font-bold tracking-tight text-slate-900">
                {t(lang, "chooseRole")}
              </h2>
              <p className="mt-1 text-sm text-slate-600">{t(lang, "chooseRoleSub")}</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {demoUsers.map((u) => (
                <button
                  key={u.id}
                  type="button"
                  onClick={() => handleSelectRole(u.email)}
                  className="flex flex-col items-start rounded-2xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-slate-900 hover:shadow-md"
                >
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-800">
                    {u.role.replace("_", " ")}
                  </span>
                  <span className="mt-3 text-base font-semibold text-slate-900">{u.full_name}</span>
                  <span className="mt-1 text-xs text-slate-600">
                    {ROLE_DESCRIPTIONS[u.role] ?? u.email}
                  </span>
                </button>
              ))}
            </div>
            <p className="text-center text-xs text-slate-500">
              Safety boundary: AI proposes structured intake only. Humans confirm, approve, repair,
              and verify closure. FactoryPilot AI never controls machinery directly.
            </p>
          </section>
        ) : user.role === "OPERATOR" ? (
          <OperatorView
            token={token}
            user={user}
            lang={lang}
            machines={machines}
            workOrders={workOrders}
            preselectedMachineCode={qrMachineCode}
            onRefresh={refresh}
          />
        ) : user.role === "SUPERVISOR" ? (
          <SupervisorView
            token={token}
            lang={lang}
            machines={machines}
            technicians={technicians}
            workOrders={workOrders}
            summary={summary}
            onRefresh={refresh}
          />
        ) : user.role === "TECHNICIAN" ? (
          <TechnicianView token={token} workOrders={workOrders} onRefresh={refresh} />
        ) : (
          <AdminView
            token={token}
            lang={lang}
            machines={machines}
            workOrders={workOrders}
            summary={summary}
            sarvamConfigured={status ? status.sarvam_configured : null}
            onRefresh={refresh}
          />
        )}
      </main>
    </div>
  );
}
