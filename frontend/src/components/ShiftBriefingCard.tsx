import { useState } from "react";
import { downloadMaintenanceCsv, generateShiftBriefing } from "../services/api";
import type { ShiftBriefingResponse } from "../types/system";

interface ShiftBriefingCardProps {
  token: string;
}

export function ShiftBriefingCard({ token }: ShiftBriefingCardProps) {
  const [lang, setLang] = useState("en-IN");
  const [briefing, setBriefing] = useState<ShiftBriefingResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleGenerate() {
    setBusy(true);
    setError(null);
    try {
      setBriefing(await generateShiftBriefing(token, lang, true));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate briefing");
    } finally {
      setBusy(false);
    }
  }

  async function handleExport() {
    setError(null);
    try {
      await downloadMaintenanceCsv(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed");
    }
  }

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            6:00 PM Owner Briefing & Audit Export
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Spoken 20-second shift handover powered by Sarvam 105B + Bulbul v4-flash (cached,
            factual live data only).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={lang}
            onChange={(e) => setLang(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium"
          >
            <option value="en-IN">English</option>
            <option value="hi-IN">हिन्दी (Hindi)</option>
            <option value="kn-IN">ಕನ್ನಡ (Kannada)</option>
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={handleGenerate}
            className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {busy ? "Generating..." : "Generate Spoken Briefing"}
          </button>
          <button
            type="button"
            onClick={handleExport}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Export CSV
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {error}
        </div>
      )}

      {briefing && (
        <div className="space-y-2 rounded-xl bg-slate-900 p-4 text-white">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
            <span className="font-semibold text-emerald-400">
              {briefing.llm_fallback_used ? "Factual Fallback Briefing" : briefing.llm_model}
              {briefing.llm_cache_hit ? " · cached" : ` · ${briefing.llm_latency_ms}ms`}
            </span>
            <span>{briefing.language_code}</span>
          </div>
          <p className="text-sm leading-relaxed">{briefing.summary_text}</p>
          {briefing.audio_base64 ? (
            <audio
              controls
              src={`data:audio/${briefing.audio_codec};base64,${briefing.audio_base64}`}
              className="mt-2 w-full"
            />
          ) : (
            <p className="text-xs text-amber-300">
              Audio unavailable — readable text briefing shown above.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
