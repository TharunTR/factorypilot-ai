import { useEffect, useState } from "react";
import { VoiceRecorder } from "../../components/VoiceRecorder";
import { OpsRecoveryHub } from "../ops-recovery/OpsRecoveryHub";
import {
  correctTranscript,
  createWorkOrder,
  postWorkOrderAction,
  speakConfirmation,
  transcribeAudio,
} from "../../services/api";
import type {
  MachinePublic,
  UserPublic,
  WorkOrderPublic,
} from "../../types/system";
import { t, type UiLang } from "../../utils/i18n";

interface OperatorViewProps {
  token: string;
  user: UserPublic;
  lang: UiLang;
  machines: MachinePublic[];
  workOrders: WorkOrderPublic[];
  preselectedMachineCode?: string | null;
  onRefresh: () => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  DRAFT: "bg-slate-100 text-slate-800",
  NEEDS_CLARIFICATION: "bg-amber-100 text-amber-900",
  SUBMITTED: "bg-blue-100 text-blue-800",
  PENDING_APPROVAL: "bg-indigo-100 text-indigo-800",
  APPROVED: "bg-emerald-100 text-emerald-800",
  ASSIGNED: "bg-cyan-100 text-cyan-800",
  IN_PROGRESS: "bg-orange-100 text-orange-800",
  PENDING_VERIFICATION: "bg-purple-100 text-purple-800",
  CLOSED: "bg-emerald-700 text-white",
  REJECTED: "bg-red-100 text-red-800",
  CANCELLED: "bg-slate-200 text-slate-600",
};

export function OperatorView({
  token,
  user,
  lang,
  machines,
  workOrders,
  preselectedMachineCode,
  onRefresh,
}: OperatorViewProps) {
  const [selectedMachineId, setSelectedMachineId] = useState("");

  useEffect(() => {
    if (!preselectedMachineCode || selectedMachineId) return;
    const match = machines.find(
      (m) => m.machine_code.toUpperCase() === preselectedMachineCode.toUpperCase()
    );
    if (match) {
      setSelectedMachineId(match.id);
    }
  }, [preselectedMachineCode, machines, selectedMachineId]);
  const [reportText, setReportText] = useState("");
  const [rawTranscript, setRawTranscript] = useState<string | null>(null);
  const [inputMode, setInputMode] = useState<"TEXT" | "VOICE">("TEXT");
  const [operatingStatus, setOperatingStatus] = useState("UNKNOWN");
  const [busyStage, setBusyStage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [activeWo, setActiveWo] = useState<WorkOrderPublic | null>(null);
  const [transcriptDraft, setTranscriptDraft] = useState("");
  const [clarifyMachineId, setClarifyMachineId] = useState("");
  const [clarifyStatus, setClarifyStatus] = useState("STOPPED");
  const [clarifySymptom, setClarifySymptom] = useState("");
  const [clarifyAnswers, setClarifyAnswers] = useState<Record<number, string>>({});
  const [spoken, setSpoken] = useState<{ text: string; audio: string | null } | null>(null);
  const [sttInfo, setSttInfo] = useState<string | null>(null);
  const [draftIdempotencyKey, setDraftIdempotencyKey] = useState<string>(
    () => `op-${user.id}-${crypto.randomUUID()}`
  );

  const selectedMachine = machines.find((m) => m.id === selectedMachineId);

  function loadWoForReview(wo: WorkOrderPublic) {
    setActiveWo(wo);
    setTranscriptDraft(wo.transcript_corrected ?? wo.transcript_raw ?? "");
    setClarifyMachineId(wo.machine_id ?? "");
    setClarifyStatus(
      wo.reported_operating_status !== "UNKNOWN" ? wo.reported_operating_status : "STOPPED"
    );
    setClarifySymptom(wo.reported_symptoms.join(", "));
    setClarifyAnswers({});
  }

  async function handleAudioReady(file: File) {
    setError(null);
    setBanner(null);
    setBusyStage("stt");
    try {
      const terms = selectedMachine
        ? [selectedMachine.machine_code, ...selectedMachine.keyterms].join(", ")
        : machines.flatMap((m) => [m.machine_code, ...m.keyterms]).slice(0, 45).join(", ");
      const res = await transcribeAudio(token, file, "codemix", terms);
      setInputMode("VOICE");
      setRawTranscript(res.transcript);
      setReportText(res.transcript);
      setDraftIdempotencyKey(`op-${user.id}-${crypto.randomUUID()}`);
      setSttInfo(
        `${res.model} · ${res.language_code ?? "auto"} · ${res.latency_ms}ms${res.cache_hit ? " (cached)" : ""}`
      );
      setBanner("Voice transcribed. Review or edit below, then create the draft report.");
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} — you can type the report manually below.`
          : "Transcription failed — type manually below."
      );
    } finally {
      setBusyStage(null);
    }
  }

  async function handleCreateDraft() {
    if (reportText.trim().length < 3) return;
    setError(null);
    setBanner(null);
    setBusyStage("extract");
    try {
      const res = await createWorkOrder(token, {
        idempotency_key: draftIdempotencyKey,
        machine_id: selectedMachineId || null,
        original_report_text: reportText.trim(),
        original_language: lang,
        input_mode: inputMode,
        transcript_raw: rawTranscript,
        reported_operating_status: operatingStatus,
        run_ai_extraction: true,
      });
      loadWoForReview(res.work_order);
      setReportText("");
      setRawTranscript(null);
      setSttInfo(null);
      setInputMode("TEXT");
      setDraftIdempotencyKey(`op-${user.id}-${crypto.randomUUID()}`);
      setBanner(
        res.open_issue_warning
          ? `Draft ${res.work_order.id} created. ${res.open_issue_warning}`
          : `Draft ${res.work_order.id} created (${res.work_order.status}). Review before sending.`
      );
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create draft report");
    } finally {
      setBusyStage(null);
    }
  }

  async function handleSaveCorrection() {
    if (!activeWo || !transcriptDraft.trim()) return;
    setError(null);
    try {
      const updated = await correctTranscript(token, activeWo.id, transcriptDraft.trim());
      loadWoForReview(updated);
      setBanner("Transcript correction saved (original remains locked).");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save correction");
    }
  }

  async function handleSaveClarification() {
    if (!activeWo) return;
    setError(null);
    const questions = activeWo.clarification_questions.length
      ? activeWo.clarification_questions
      : ["Confirm missing breakdown details"];
    const answers = questions.map((q, idx) => ({
      question: q,
      answer: (clarifyAnswers[idx] ?? "").trim() || `${clarifyStatus} / ${clarifySymptom || "confirmed"}`,
    }));
    try {
      const updated = await postWorkOrderAction(token, activeWo.id, "clarify", {
        machine_id: clarifyMachineId || null,
        reported_operating_status: clarifyStatus,
        reported_symptoms: clarifySymptom
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        answers,
      });
      loadWoForReview(updated);
      setBanner(`${updated.id} updated — review and send to supervisor.`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save clarification");
    }
  }

  async function handleConfirmSubmit() {
    if (!activeWo) return;
    setError(null);
    setBusyStage("submit");
    try {
      const submitted = await postWorkOrderAction(token, activeWo.id, "submit", {
        confirm_original_reviewed: true,
        machine_id: activeWo.machine_id ?? (clarifyMachineId || null),
        reported_operating_status:
          activeWo.reported_operating_status !== "UNKNOWN"
            ? activeWo.reported_operating_status
            : clarifyStatus,
        reported_symptoms:
          activeWo.reported_symptoms.length > 0
            ? activeWo.reported_symptoms
            : clarifySymptom
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
      });
      setActiveWo(submitted);
      setBanner(`Submitted ${submitted.id} to Supervisor (${submitted.status}).`);
      await onRefresh();

      const msg =
        lang === "hi-IN"
          ? `वर्क ऑर्डर ${submitted.id} ${submitted.machine_code ?? "मशीन"} के लिए सुपरवाइज़र को भेज दिया गया है।`
          : lang === "kn-IN"
            ? `ವರ್ಕ್ ಆರ್ಡರ್ ${submitted.id} ${submitted.machine_code ?? "ಯಂತ್ರ"} ಮೇಲ್ವಿಚಾರಕರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ.`
            : `Work order ${submitted.id} for ${submitted.machine_code ?? "your machine"} has been sent to the supervisor.`;
      const tts = await speakConfirmation(token, msg, lang);
      setSpoken({ text: tts.text, audio: tts.audio_base64 });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setBusyStage(null);
    }
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}
      {banner && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {banner}
        </div>
      )}

      {spoken && (
        <div className="rounded-xl border border-slate-200 bg-slate-900 p-4 text-white">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium uppercase tracking-wide text-emerald-400">
              {t(lang, "listenSummary")} (Bulbul v4-flash)
            </span>
          </div>
          <p className="mt-1 text-sm">{spoken.text}</p>
          {spoken.audio && (
            <audio
              controls
              src={`data:audio/wav;base64,${spoken.audio}`}
              className="mt-3 w-full"
            />
          )}
        </div>
      )}

      {/* Main voice-first intake card */}
      <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{t(lang, "reportTitle")}</h2>
          <p className="mt-1 text-sm text-slate-600">{t(lang, "reportSub")}</p>
        </div>

        {/* Step 1: Touch-friendly machine selector */}
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {t(lang, "step1")}
          </h3>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {machines.map((m) => {
              const selected = selectedMachineId === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => {
                    setSelectedMachineId(m.id);
                    setDraftIdempotencyKey(`op-${user.id}-${crypto.randomUUID()}`);
                  }}
                  className={`rounded-xl border p-3 text-left transition ${
                    selected
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-slate-50 text-slate-900 hover:border-slate-400"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">{m.machine_code}</span>
                    {m.open_work_order_count > 0 && (
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          selected
                            ? "bg-amber-400 text-slate-950"
                            : "bg-amber-100 text-amber-900"
                        }`}
                      >
                        {m.open_work_order_count} {t(lang, "openCount")}
                      </span>
                    )}
                  </div>
                  <div className={`mt-1 text-xs ${selected ? "text-slate-300" : "text-slate-500"}`}>
                    {m.location_zone} · {m.category}
                  </div>
                </button>
              );
            })}
            <button
              type="button"
              onClick={() => setSelectedMachineId("")}
              className={`rounded-xl border border-dashed p-3 text-left text-xs font-medium transition ${
                selectedMachineId === ""
                  ? "border-slate-900 bg-slate-100 text-slate-900"
                  : "border-slate-300 bg-white text-slate-600 hover:border-slate-400"
              }`}
            >
              {t(lang, "notSureMachine")}
            </button>
          </div>
        </div>

        {/* Step 2: Voice Recorder + Text Fallback */}
        <div className="space-y-3 border-t border-slate-100 pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {t(lang, "step2")}
          </h3>
          <VoiceRecorder
            lang={lang}
            busy={busyStage === "stt"}
            disabled={busyStage === "extract"}
            onAudioReady={handleAudioReady}
          />
          {sttInfo && (
            <div className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs text-slate-600">
              Transcribed via {sttInfo}
            </div>
          )}

          <div className="space-y-2 pt-1">
            <label className="block text-xs font-medium text-slate-600">{t(lang, "orType")}</label>
            <textarea
              rows={3}
              value={reportText}
              onChange={(e) => {
                setReportText(e.target.value);
                setDraftIdempotencyKey(`op-${user.id}-${crypto.randomUUID()}`);
              }}
              placeholder={t(lang, "reportPlaceholder")}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-slate-900 focus:outline-none"
            />
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={operatingStatus}
                onChange={(e) => setOperatingStatus(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="UNKNOWN">Status: Auto-detect</option>
                <option value="STOPPED">STOPPED</option>
                <option value="RUNNING_DEGRADED">RUNNING_DEGRADED</option>
                <option value="INTERMITTENT">INTERMITTENT</option>
              </select>
              <button
                type="button"
                disabled={reportText.trim().length < 3 || busyStage !== null}
                onClick={handleCreateDraft}
                className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                {busyStage === "extract" ? t(lang, "analyzing") : t(lang, "createDraft")}
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Active Draft Review / Clarification / Submit Drawer */}
      {activeWo && (
        <section className="space-y-4 rounded-xl border-2 border-slate-900 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-slate-900">
                {activeWo.id} · {activeWo.machine_code ?? "Machine TBD"}
              </h3>
              <p className="text-xs text-slate-500">
                Extraction: {activeWo.extraction_status} · Input: {activeWo.input_mode}
              </p>
            </div>
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${
                STATUS_BADGE[activeWo.status] ?? "bg-slate-100 text-slate-800"
              }`}
            >
              {activeWo.status}
            </span>
          </div>

          {activeWo.duplicate_open_work_order_ids.length > 0 && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              Duplicate alert: open work order(s) already exist for this machine:{" "}
              <strong>{activeWo.duplicate_open_work_order_ids.join(", ")}</strong>
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                {t(lang, "rawImmutable")}
              </div>
              <p className="mt-1 text-sm text-slate-900">{activeWo.original_report_text}</p>
              {activeWo.transcript_raw &&
                activeWo.transcript_raw !== activeWo.original_report_text && (
                  <p className="mt-1 text-xs text-slate-600">
                    Raw transcript: {activeWo.transcript_raw}
                  </p>
                )}
            </div>

            <div className="rounded-lg border border-indigo-200 bg-indigo-50/60 p-3">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-indigo-700">
                {t(lang, "aiProposal")}
              </div>
              <dl className="mt-1 space-y-1 text-xs text-slate-800">
                <div>
                  <span className="font-medium">Machine:</span>{" "}
                  {activeWo.machine_code ?? activeWo.ai_extracted?.machine_code_candidate ?? "Missing"}
                </div>
                <div>
                  <span className="font-medium">Symptoms:</span>{" "}
                  {activeWo.reported_symptoms.join(", ") || "Missing"}
                </div>
                <div>
                  <span className="font-medium">Operating Status:</span>{" "}
                  {activeWo.reported_operating_status}
                </div>
                <div>
                  <span className="font-medium">Proposed Priority:</span>{" "}
                  {activeWo.proposed_priority}
                </div>
              </dl>
              {activeWo.uncertainty_flags.length > 0 && (
                <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-amber-800">
                  {activeWo.uncertainty_flags.map((f, i) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {(activeWo.status === "DRAFT" || activeWo.status === "NEEDS_CLARIFICATION") && (
            <div className="space-y-2">
              <label className="block text-xs font-medium text-slate-700">
                {t(lang, "correctedLabel")}
              </label>
              <div className="flex flex-wrap gap-2">
                <input
                  type="text"
                  value={transcriptDraft}
                  onChange={(e) => setTranscriptDraft(e.target.value)}
                  placeholder="Edit wording without overwriting original report"
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="button"
                  onClick={handleSaveCorrection}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  {t(lang, "saveCorrection")}
                </button>
              </div>
            </div>
          )}

          {activeWo.status === "NEEDS_CLARIFICATION" && (
            <div className="space-y-3 rounded-lg border border-amber-300 bg-amber-50 p-4">
              <h4 className="text-sm font-semibold text-amber-950">
                {t(lang, "needsClarificationTitle")}
              </h4>
              <div className="grid gap-3 sm:grid-cols-3">
                <select
                  value={clarifyMachineId}
                  onChange={(e) => setClarifyMachineId(e.target.value)}
                  className="rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">Select machine</option>
                  {machines.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.machine_code} — {m.name}
                    </option>
                  ))}
                </select>
                <select
                  value={clarifyStatus}
                  onChange={(e) => setClarifyStatus(e.target.value)}
                  className="rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="STOPPED">STOPPED</option>
                  <option value="RUNNING_DEGRADED">RUNNING_DEGRADED</option>
                  <option value="INTERMITTENT">INTERMITTENT</option>
                </select>
                <input
                  type="text"
                  value={clarifySymptom}
                  onChange={(e) => setClarifySymptom(e.target.value)}
                  placeholder="Symptoms (comma-separated)"
                  className="rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              {activeWo.clarification_questions.map((q, idx) => (
                <div key={idx} className="space-y-1">
                  <label className="block text-xs font-medium text-amber-950">{q}</label>
                  <input
                    type="text"
                    value={clarifyAnswers[idx] ?? ""}
                    onChange={(e) =>
                      setClarifyAnswers((prev) => ({ ...prev, [idx]: e.target.value }))
                    }
                    className="w-full rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
              ))}
              <button
                type="button"
                onClick={handleSaveClarification}
                className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-semibold text-white hover:bg-amber-700"
              >
                {t(lang, "saveClarification")}
              </button>
            </div>
          )}

          {activeWo.status === "DRAFT" && (
            <button
              type="button"
              disabled={busyStage === "submit"}
              onClick={handleConfirmSubmit}
              className="w-full rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50 sm:w-auto"
            >
              {t(lang, "confirmSend")}
            </button>
          )}
        </section>
      )}

      {/* My Reports */}
      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900">
          {t(lang, "myReports")} ({workOrders.length})
        </h3>
        {workOrders.length === 0 ? (
          <p className="text-sm text-slate-500">{t(lang, "noReports")}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {workOrders.map((wo) => (
              <li key={wo.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <div>
                  <div className="text-sm font-medium text-slate-900">
                    {wo.id} · {wo.machine_code ?? "Unassigned"}
                  </div>
                  <div className="text-xs text-slate-500">{wo.original_report_text}</div>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      STATUS_BADGE[wo.status] ?? "bg-slate-100 text-slate-800"
                    }`}
                  >
                    {wo.status}
                  </span>
                  {(wo.status === "DRAFT" || wo.status === "NEEDS_CLARIFICATION") && (
                    <button
                      type="button"
                      onClick={() => loadWoForReview(wo)}
                      className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Open
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
      {/* Pre-Breakdown Warning Observations (voice/text, non-sensor) */}
      <OpsRecoveryHub
        token={token}
        machines={machines}
        workOrders={workOrders}
        lang={lang}
        operatorOnly
      />
    </div>
  );
}
