import { useEffect, useState } from "react";
import {
  classifyIncident,
  listManuals,
  refreshManual,
  semanticSearch,
  translateOperationalText,
  uploadManual,
} from "../../services/api";
import type {
  MachinePublic,
  ManualDocumentPublic,
  PrismClassifyResponse,
  SemanticSearchResponse,
  TranslateResponse,
} from "../../types/system";

interface IntelligencePanelProps {
  token: string;
  machines: MachinePublic[];
  canUploadManuals?: boolean;
}

export function IntelligencePanel({
  token,
  machines,
  canUploadManuals = true,
}: IntelligencePanelProps) {
  const [tab, setTab] = useState<"manuals" | "search" | "translate" | "classify">("search");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Vision manuals
  const [manuals, setManuals] = useState<ManualDocumentPublic[]>([]);
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docMode, setDocMode] = useState<"extract" | "parse">("extract");
  const [docMachineId, setDocMachineId] = useState("");

  // Semantic search
  const [query, setQuery] = useState("spindle vibration");
  const [searchRes, setSearchRes] = useState<SemanticSearchResponse | null>(null);

  // Mayura translate
  const [trText, setTrText] = useState("Check CNC-04 coolant pump before restarting.");
  const [trTarget, setTrTarget] = useState("hi-IN");
  const [trMode, setTrMode] = useState<"formal" | "modern-colloquial" | "code-mixed">(
    "modern-colloquial"
  );
  const [trRes, setTrRes] = useState<TranslateResponse | null>(null);

  // Prism classify
  const [clsText, setClsText] = useState("CNC-04 spindle is vibrating loudly and stopped.");
  const [clsRes, setClsRes] = useState<PrismClassifyResponse | null>(null);

  useEffect(() => {
    if (tab === "manuals") {
      listManuals(token)
        .then(setManuals)
        .catch(() => {});
    }
  }, [tab, token]);

  async function handleUploadManual() {
    if (!docFile) return;
    setBusy(true);
    setError(null);
    try {
      await uploadManual(token, docFile, docMode, docMachineId || undefined);
      setDocFile(null);
      setManuals(await listManuals(token));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Manual upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleRefreshDoc(docId: string) {
    setError(null);
    try {
      await refreshManual(token, docId);
      setManuals(await listManuals(token));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Refresh failed");
    }
  }

  async function handleSearch() {
    setBusy(true);
    setError(null);
    try {
      setSearchRes(await semanticSearch(token, query));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Semantic search failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleTranslate() {
    setBusy(true);
    setError(null);
    try {
      setTrRes(await translateOperationalText(token, trText, trTarget, trMode));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Translation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleClassify() {
    setBusy(true);
    setError(null);
    try {
      setClsRes(await classifyIncident(token, clsText));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Classification failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-slate-900">Sarvam AI Intelligence Suite</h3>
          <p className="text-xs text-slate-500">
            Sarvam Vision · EmbeddingGemma 2 · Mayura v1 · Sarvam Prism
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "manuals", label: "Manuals (Vision)" },
            { id: "search", label: "Semantic Search" },
            { id: "translate", label: "Translate (Mayura)" },
            { id: "classify", label: "Classify (Prism)" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id as typeof tab);
                setError(null);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                tab === item.id
                  ? "bg-slate-900 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {error}
        </div>
      )}

      {tab === "manuals" && (
        <div className="space-y-4">
          {canUploadManuals && (
            <div className="grid gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-4">
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,.tiff,.tif"
                onChange={(e) => setDocFile(e.target.files?.[0] ?? null)}
                className="text-xs text-slate-700 sm:col-span-2"
              />
              <select
                value={docMachineId}
                onChange={(e) => setDocMachineId(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
              >
                <option value="">All / General manual</option>
                {machines.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.machine_code}
                  </option>
                ))}
              </select>
              <div className="flex gap-2">
                <select
                  value={docMode}
                  onChange={(e) => setDocMode(e.target.value as "extract" | "parse")}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                >
                  <option value="extract">Extract Schema</option>
                  <option value="parse">Parse Markdown</option>
                </select>
                <button
                  type="button"
                  disabled={!docFile || busy}
                  onClick={handleUploadManual}
                  className="rounded bg-slate-900 px-3 py-1 text-xs font-semibold text-white disabled:opacity-50"
                >
                  Upload
                </button>
              </div>
            </div>
          )}

          {manuals.length === 0 ? (
            <p className="text-xs text-slate-500">
              No manuals uploaded yet. Upload a CNC manual PDF or scanned checklist image to digitize
              schedules, checklists, and spare parts via Sarvam Vision.
            </p>
          ) : (
            <ul className="space-y-2">
              {manuals.map((doc) => (
                <li
                  key={doc.id}
                  className="space-y-2 rounded-lg border border-slate-200 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <strong className="text-slate-900">{doc.filename}</strong> ·{" "}
                      {doc.machine_code ?? "General"} · mode: {doc.mode} ·{" "}
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium">
                        {doc.status}
                      </span>
                      {doc.chunk_count > 0 && ` · ${doc.chunk_count} indexed chunk(s)`}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleRefreshDoc(doc.id)}
                      className="rounded border border-slate-300 px-2 py-1 font-medium hover:bg-slate-50"
                    >
                      Refresh Status
                    </button>
                  </div>
                  {doc.extracted_text && (
                    <pre className="max-h-40 overflow-auto rounded bg-slate-900 p-2 text-[11px] text-slate-100">
                      {doc.extracted_text.slice(0, 1200)}
                    </pre>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {tab === "search" && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by meaning (e.g., spindle vibration, oil leak, servo alarm)"
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={busy || query.trim().length < 2}
              onClick={handleSearch}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
            >
              {busy ? "Searching..." : "Semantic Search"}
            </button>
          </div>
          {searchRes && (
            <div className="space-y-2">
              <p className="text-xs text-slate-500">
                {searchRes.model} · {searchRes.indexed_documents} indexed item(s) ·{" "}
                {searchRes.latency_ms}ms
                {searchRes.note ? ` · ${searchRes.note}` : ""}
              </p>
              {searchRes.hits.map((hit) => (
                <div
                  key={`${hit.source_type}-${hit.source_id}-${hit.title}`}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">
                      {hit.title} {hit.machine_code ? `· ${hit.machine_code}` : ""}
                    </span>
                    <span className="rounded bg-emerald-100 px-2 py-0.5 font-medium text-emerald-800">
                      score {(hit.score * 100).toFixed(1)}%
                    </span>
                  </div>
                  <p className="mt-1 text-slate-700">{hit.snippet}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "translate" && (
        <div className="space-y-3">
          <textarea
            rows={2}
            value={trText}
            onChange={(e) => setTrText(e.target.value)}
            maxLength={1000}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={trTarget}
              onChange={(e) => setTrTarget(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="hi-IN">Hindi (hi-IN)</option>
              <option value="kn-IN">Kannada (kn-IN)</option>
              <option value="ta-IN">Tamil (ta-IN)</option>
              <option value="te-IN">Telugu (te-IN)</option>
              <option value="mr-IN">Marathi (mr-IN)</option>
              <option value="en-IN">English (en-IN)</option>
              <option value="gu-IN">Gujarati (gu-IN)</option>
              <option value="bn-IN">Bengali (bn-IN)</option>
              <option value="ml-IN">Malayalam (ml-IN)</option>
              <option value="pa-IN">Punjabi (pa-IN)</option>
              <option value="od-IN">Odia (od-IN)</option>
            </select>
            <select
              value={trMode}
              onChange={(e) => setTrMode(e.target.value as typeof trMode)}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="modern-colloquial">Modern Colloquial</option>
              <option value="code-mixed">Code-Mixed</option>
              <option value="formal">Formal</option>
            </select>
            <button
              type="button"
              disabled={busy || !trText.trim()}
              onClick={handleTranslate}
              className="rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              {busy ? "Translating..." : "Translate"}
            </button>
          </div>
          {trRes && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div className="text-slate-900">{trRes.translated_text}</div>
              <div className="mt-1 text-xs text-slate-500">
                {trRes.model} · {trRes.source_language_code ?? "auto"} → {trRes.target_language_code}{" "}
                · {trRes.latency_ms}ms{trRes.cache_hit ? " (cached)" : ""}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "classify" && (
        <div className="space-y-3">
          <textarea
            rows={2}
            value={clsText}
            onChange={(e) => setClsText(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="button"
            disabled={busy || clsText.trim().length < 3}
            onClick={handleClassify}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
          >
            {busy ? "Classifying..." : "Classify with Sarvam Prism"}
          </button>
          {clsRes && (
            <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <div className="flex flex-wrap gap-3">
                <div>
                  <span className="text-slate-500">Incident Type:</span>{" "}
                  <strong className="text-slate-900">{clsRes.incident_type.choice}</strong> (
                  {(clsRes.incident_type.confidence * 100).toFixed(1)}%)
                </div>
                <div>
                  <span className="text-slate-500">Suggested Queue:</span>{" "}
                  <strong className="text-slate-900">{clsRes.review_queue.choice}</strong> (
                  {(clsRes.review_queue.confidence * 100).toFixed(1)}%)
                </div>
                <div className="text-slate-500">
                  {clsRes.model} · {clsRes.latency_ms}ms{clsRes.cache_hit ? " (cached)" : ""}
                </div>
              </div>
              <div className="space-y-1">
                {Object.entries(clsRes.incident_type.probabilities)
                  .sort((a, b) => b[1] - a[1])
                  .map(([label, prob]) => (
                    <div key={label} className="flex items-center gap-2">
                      <span className="w-36 truncate text-slate-700">{label}</span>
                      <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className="h-full bg-slate-900"
                          style={{ width: `${Math.round(prob * 100)}%` }}
                        />
                      </div>
                      <span className="w-12 text-right font-mono text-slate-600">
                        {(prob * 100).toFixed(1)}%
                      </span>
                    </div>
                  ))}
              </div>
              <p className="rounded bg-amber-50 px-2 py-1 text-amber-900">{clsRes.safety_notice}</p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
