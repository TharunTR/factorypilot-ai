import { useEffect, useRef, useState } from "react";
import { t, type UiLang } from "../utils/i18n";

interface VoiceRecorderProps {
  lang: UiLang;
  disabled?: boolean;
  busy?: boolean;
  onAudioReady: (file: File) => void;
}

const MAX_SECONDS = 30;

export function VoiceRecorder({ lang, disabled, busy, onAudioReady }: VoiceRecorderProps) {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function cleanupTimer() {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }

  function stopRecording() {
    cleanupTimer();
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    setRecording(false);
  }

  async function startRecording() {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Live microphone recording is not supported in this browser. Upload an audio clip or type below.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : MediaRecorder.isTypeSupported("audio/mp4")
            ? "audio/mp4"
            : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        const blobType = recorder.mimeType || "audio/webm";
        const ext = blobType.includes("mp4") ? "mp4" : "webm";
        const blob = new Blob(chunksRef.current, { type: blobType.split(";")[0] });
        if (blob.size > 0) {
          onAudioReady(new File([blob], `voice-report-${Date.now()}.${ext}`, { type: blob.type }));
        }
        setSeconds(0);
      };

      recorder.start();
      setRecording(true);
      setSeconds(0);
      let elapsed = 0;
      timerRef.current = window.setInterval(() => {
        elapsed += 1;
        setSeconds(elapsed);
        if (elapsed >= MAX_SECONDS) {
          stopRecording();
        }
      }, 1000);
    } catch {
      setError("Microphone permission denied or unavailable. Use audio upload or text input below.");
    }
  }

  const pct = Math.min(100, Math.round((seconds / MAX_SECONDS) * 100));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={disabled || busy}
          onClick={recording ? stopRecording : startRecording}
          className={`flex min-h-[52px] items-center gap-3 rounded-xl px-6 py-3 text-sm font-semibold shadow-sm transition disabled:opacity-50 ${
            recording
              ? "bg-red-600 text-white hover:bg-red-700"
              : "bg-slate-900 text-white hover:bg-slate-800"
          }`}
        >
          <span
            className={`inline-block h-3 w-3 rounded-full ${
              recording ? "animate-pulse bg-white" : "bg-emerald-400"
            }`}
          />
          {busy
            ? t(lang, "transcribing")
            : recording
              ? `${t(lang, "stopRecording")} (0:${String(seconds).padStart(2, "0")})`
              : t(lang, "tapToRecord")}
        </button>

        <label className="cursor-pointer rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">
          {t(lang, "uploadAudio")}
          <input
            type="file"
            accept="audio/*,.wav,.mp3,.m4a,.ogg,.webm,.flac,.aac"
            className="hidden"
            disabled={disabled || busy || recording}
            onChange={(e) => {
              const picked = e.target.files?.[0];
              if (picked) onAudioReady(picked);
              e.target.value = "";
            }}
          />
        </label>
      </div>

      {recording ? (
        <div className="space-y-1">
          <div className="h-2 w-full overflow-hidden rounded-full bg-red-100">
            <div className="h-full bg-red-600 transition-all" style={{ width: `${pct}%` }} />
          </div>
          <p className="text-xs font-medium text-red-700">
            Recording... {MAX_SECONDS - seconds}s remaining
          </p>
        </div>
      ) : (
        <p className="text-xs text-slate-500">{t(lang, "recordingHint")}</p>
      )}

      {error && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          {error}
        </div>
      )}
    </div>
  );
}
