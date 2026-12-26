import { useState } from "react";
import { semanticSearch, translateOperationalText } from "../services/api";
import type {
  SemanticSearchResponse,
  TranslateResponse,
  WorkOrderPublic,
} from "../types/system";

interface SmartAssistStripProps {
  token: string;
  workOrder: WorkOrderPublic;
  defaultTranslateLang?: string;
}

export function SmartAssistStrip({
  token,
  workOrder,
  defaultTranslateLang = "kn-IN",
}: SmartAssistStripProps) {
  const [trLang, setTrLang] = useState(defaultTranslateLang);
  const [trRes, setTrRes] = useState<TranslateResponse | null>(null);
  const [trBusy, setTrBusy] = useState(false);

  const [simRes, setSimRes] = useState<SemanticSearchResponse | null>(null);
  const [simBusy, setSimBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const sourceText = workOrder.transcript_corrected ?? workOrder.original_report_text;
  const searchQuery = [sourceText, ...workOrder.reported_symptoms].join(" ").slice(0, 400);

  async function handleTranslate() {
    setTrBusy(true);
    setErr(null);
    try {
      setTrRes(await translateOperationalText(token, sourceText, trLang, "modern-colloquial"));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Translation failed");
    } finally {
      setTrBusy(false);
    }
  }

  async function handleFindSimilar() {
    setSimBusy(true);
    setErr(null);
    try {
      setSimRes(await semanticSearch(token, searchQuery, undefined, workOrder.id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Similar-issue lookup failed");
    } finally {
      setSimBusy(false);
    }
  }

  return (
    <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/80 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold uppercase tracking-wide text-slate-500">Smart Assist</span>
          {workOrder.prism_classification && (
            <span
              title={workOrder.prism_classification.safety_notice}
              className="rounded-full bg-indigo-100 px-2.5 py-0.5 font-medium text-indigo-800"
            >
              {workOrder.prism_classification.incident_type.choice} (
              {(workOrder.prism_classification.incident_type.confidence * 100).toFixed(0)}%) →{" "}
              {workOrder.prism_classification.review_queue.choice}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1">
            <select
              value={trLang}
              onChange={(e) => setTrLang(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
            >
              <option value="kn-IN">Kannada</option>
              <option value="hi-IN">Hindi</option>
              <option value="ta-IN">Tamil</option>
              <option value="te-IN">Telugu</option>
              <option value="mr-IN">Marathi</option>
              <option value="en-IN">English</option>
            </select>
            <button
              type="button"
              disabled={trBusy}
              onClick={handleTranslate}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50"
            >
              {trBusy ? "Translating..." : "Translate"}
            </button>
          </div>
          <button
            type="button"
            disabled={simBusy}
            onClick={handleFindSimilar}
            className="rounded-lg bg-slate-900 px-3 py-1 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {simBusy ? "Searching..." : "Similar Past Issues & Manual Tips"}
          </button>
        </div>
      </div>

      {err && <p className="text-xs text-red-700">{err}</p>}

      {trRes && (
        <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900">
          <div className="font-medium">{trRes.translated_text}</div>
          <div className="mt-0.5 text-[11px] text-slate-500">
            {trRes.model} · {trRes.source_language_code ?? "auto"} → {trRes.target_language_code}
            {trRes.cache_hit ? " · cached" : ` · ${trRes.latency_ms}ms`}
          </div>
        </div>
      )}

      {simRes && (
        <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-2.5 text-xs">
          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span>
              Matches across past repairs & digitized manuals ({simRes.model} ·{" "}
              {simRes.latency_ms}ms)
            </span>
            {simRes.fallback_used && <span className="text-amber-700">keyword fallback</span>}
          </div>
          {simRes.hits.length === 0 ? (
            <p className="text-slate-500">No other past work orders or uploaded manuals yet.</p>
          ) : (
            <ul className="space-y-1.5">
              {simRes.hits.map((hit) => (
                <li
                  key={`${hit.source_type}-${hit.source_id}-${hit.title}`}
                  className="rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">
                      {hit.source_type === "manual" ? "Manual" : "Past Repair"} · {hit.title}
                      {hit.machine_code ? ` · ${hit.machine_code}` : ""}
                    </span>
                    <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                      {(hit.score * 100).toFixed(0)}% match
                    </span>
                  </div>
                  <p className="mt-0.5 text-slate-700">{hit.snippet}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
