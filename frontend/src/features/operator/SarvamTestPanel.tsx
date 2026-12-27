import { useState } from "react";
import {
  extractBreakdown,
  runSarvamSmokeTest,
  speakConfirmation,
  transcribeAudio,
} from "../../services/api";
import type {
  ExtractionResponse,
  SmokeTestResponse,
  SpeakResponse,
  TranscriptionResponse,
} from "../../types/system";

interface SarvamTestPanelProps {
  token: string;
  configured: boolean | null;
}

export function SarvamTestPanel({ token, configured }: SarvamTestPanelProps) {
  const [smoke, setSmoke] = useState<SmokeTestResponse | null>(null);
  const [reportText, setReportText] = useState(
    "CNC-04 spindle is making a grinding noise and stopped during Shift A."
  );
  const [extraction, setExtraction] = useState<ExtractionResponse | null>(null);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [transcript, setTranscript] = useState<TranscriptionResponse | null>(null);
  const [ttsText, setTtsText] = useState("FactoryPilot AI report received for CNC 04.");
  const [ttsLang, setTtsLang] = useState("en-IN");
  const [ttsRes, setTtsRes] = useState<SpeakResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [panelError, setPanelError] = useState<string | null>(null);

  async function handleSmoke() {
    setBusy("smoke");
    setPanelError(null);
    try {
      setSmoke(await runSarvamSmokeTest(token));
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "Smoke test failed");
    } finally {
      setBusy(null);
    }
  }

  async function handleExtract() {
    setBusy("extract");
    setPanelError(null);
    try {
      setExtraction(await extractBreakdown(token, reportText, ["CNC-04", "VMC-02", "LATHE-01"]));
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "Extraction failed");
    } finally {
      setBusy(null);
    }
  }

  async function handleTranscribe() {
    if (!audioFile) return;
    setBusy("stt");
    setPanelError(null);
    try {
      const res = await transcribeAudio(token, audioFile);
      setTranscript(res);
      if (res.transcript) {
        setReportText(res.transcript);
      }
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "Transcription failed");
    } finally {
      setBusy(null);
    }
  }

  async function handleSpeak() {
    setBusy("tts");
    setPanelError(null);
    try {
      setTtsRes(await speakConfirmation(token, ttsText, ttsLang));
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "TTS request failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="space-y-5 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Sarvam AI API Verification Panel
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Test live <code className="rounded bg-slate-100 px-1">saaras:v4</code>,{" "}
            <code className="rounded bg-slate-100 px-1">sarvam-105b</code>, and{" "}
            <code className="rounded bg-slate-100 px-1">bulbul:v4-flash</code> endpoints.
          </p>
        </div>
        <button
          type="button"
          onClick={handleSmoke}
          disabled={busy !== null}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {busy === "smoke" ? "Testing..." : "Run Smoke Test"}
        </button>
      </div>

      {configured === false && (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <code>SARVAM_API_KEY</code> is not configured in <code>.env</code>. Copy{" "}
          <code>.env.example</code> to <code>.env</code>, add your key locally, and restart the
          backend to run live API calls.
        </div>
      )}

      {panelError && (
        <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {panelError}
        </div>
      )}

      {smoke && (
        <ul className="space-y-2">
          {smoke.results.map((r) => (
            <li
              key={r.product}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm"
            >
              <div>
                <span
                  className={`mr-2 inline-block rounded px-2 py-0.5 text-xs font-semibold ${
                    r.ok ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                  }`}
                >
                  {r.ok ? "PASS" : "CHECK"}
                </span>
                <span className="font-medium text-slate-900">{r.product}</span>{" "}
                <span className="text-slate-500">({r.model})</span>
              </div>
              <span className="text-xs text-slate-600">
                {r.latency_ms != null ? `${r.latency_ms}ms · ` : ""}
                {r.detail}
              </span>
            </li>
          ))}
        </ul>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        <div className="space-y-3 rounded-md border border-slate-200 p-4">
          <h3 className="text-sm font-semibold text-slate-900">1. Saaras v4 — Audio to Text</h3>
          <input
            type="file"
            accept="audio/*,.wav,.mp3,.m4a,.ogg,.webm,.flac,.aac"
            onChange={(e) => setAudioFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm text-slate-600 file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700"
          />
          <button
            type="button"
            onClick={handleTranscribe}
            disabled={!audioFile || busy !== null}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            {busy === "stt" ? "Transcribing..." : "Transcribe Audio (<=30s)"}
          </button>
          {transcript && (
            <div className="rounded bg-slate-50 p-3 text-xs text-slate-700">
              <div className="font-medium text-slate-900">{transcript.transcript}</div>
              <div className="mt-1 text-slate-500">
                lang: {transcript.language_code ?? "auto"} · {transcript.latency_ms}ms
              </div>
            </div>
          )}
        </div>

        <div className="space-y-3 rounded-md border border-slate-200 p-4">
          <h3 className="text-sm font-semibold text-slate-900">2. Bulbul v4-flash — Text to Speech</h3>
          <div className="flex gap-2">
            <select
              value={ttsLang}
              onChange={(e) => setTtsLang(e.target.value)}
              className="rounded-md border border-slate-300 px-2 py-1.5 text-sm"
            >
              <option value="en-IN">en-IN</option>
              <option value="hi-IN">hi-IN</option>
              <option value="kn-IN">kn-IN</option>
              <option value="ta-IN">ta-IN</option>
              <option value="te-IN">te-IN</option>
              <option value="mr-IN">mr-IN</option>
            </select>
            <input
              type="text"
              value={ttsText}
              onChange={(e) => setTtsText(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <button
            type="button"
            onClick={handleSpeak}
            disabled={!ttsText.trim() || busy !== null}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            {busy === "tts" ? "Synthesizing..." : "Synthesize Speech"}
          </button>
          {ttsRes && (
            <div className="space-y-2 rounded bg-slate-50 p-3 text-xs text-slate-700">
              {ttsRes.audio_base64 ? (
                <audio
                  controls
                  src={`data:audio/${ttsRes.output_audio_codec};base64,${ttsRes.audio_base64}`}
                  className="w-full"
                />
              ) : (
                <p className="text-amber-800">
                  Text fallback used: {ttsRes.fallback_reason ?? "No audio returned."}
                </p>
              )}
              <p className="text-slate-500">
                {ttsRes.model} · {ttsRes.latency_ms}ms · Text: {ttsRes.text}
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="space-y-3 rounded-md border border-slate-200 p-4">
        <h3 className="text-sm font-semibold text-slate-900">
          3. Sarvam 105B — Structured Breakdown Extraction
        </h3>
        <textarea
          rows={2}
          value={reportText}
          onChange={(e) => setReportText(e.target.value)}
          className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="button"
          onClick={handleExtract}
          disabled={reportText.trim().length < 3 || busy !== null}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
        >
          {busy === "extract" ? "Extracting..." : "Extract Structured Report"}
        </button>
        {extraction && (
          <div className="space-y-2">
            <p className="text-xs text-slate-500">
              {extraction.model} · {extraction.latency_ms}ms · clarification needed:{" "}
              <strong>{extraction.requires_clarification ? "Yes" : "No"}</strong> ·{" "}
              {extraction.ai_notice}
            </p>
            <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-xs text-slate-100">
              {JSON.stringify(extraction.extraction, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </section>
  );
}
