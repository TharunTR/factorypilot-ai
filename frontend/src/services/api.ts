import type {
  AIUsageSummary,
  AuditEventPublic,
  ExtractionResponse,
  LoginResponse,
  MachinePublic,
  OperationalSummary,
  ReadinessStatus,
  ShiftBriefingResponse,
  SmokeTestResponse,
  SpeakResponse,
  SystemStatus,
  TranscriptionResponse,
  UserPublic,
  WorkOrderCreateResponse,
  WorkOrderPublic,
} from "../types/system";

const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000/api/v1";

function authHeaders(token?: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `API request failed (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: { message?: string } | string };
      if (typeof data.detail === "string") {
        message = data.detail;
      } else if (data.detail?.message) {
        message = data.detail.message;
      }
    } catch {
      // Keep default error message
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export async function getSystemStatus(): Promise<SystemStatus> {
  const res = await fetch(`${API_BASE_URL}/status`, { headers: { Accept: "application/json" } });
  return parseResponse<SystemStatus>(res);
}

export async function getReadinessStatus(): Promise<ReadinessStatus> {
  const res = await fetch(`${API_BASE_URL}/ready`, { headers: { Accept: "application/json" } });
  return parseResponse<ReadinessStatus>(res);
}

export async function getAIUsage(): Promise<AIUsageSummary> {
  const res = await fetch(`${API_BASE_URL}/ai/usage`, { headers: { Accept: "application/json" } });
  return parseResponse<AIUsageSummary>(res);
}

export async function listDemoUsers(): Promise<UserPublic[]> {
  const res = await fetch(`${API_BASE_URL}/auth/demo-users`);
  return parseResponse<UserPublic[]>(res);
}

export async function login(email: string, password: string): Promise<LoginResponse> {
  const res = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  return parseResponse<LoginResponse>(res);
}

export async function listMachines(token: string): Promise<MachinePublic[]> {
  const res = await fetch(`${API_BASE_URL}/machines`, { headers: authHeaders(token) });
  return parseResponse<MachinePublic[]>(res);
}

export async function updateMachineCostRate(
  token: string,
  machineId: string,
  rate: number | null
): Promise<MachinePublic> {
  const res = await fetch(`${API_BASE_URL}/machines/${machineId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ downtime_cost_per_hour_inr: rate }),
  });
  return parseResponse<MachinePublic>(res);
}

export async function listTechnicians(token: string): Promise<UserPublic[]> {
  const res = await fetch(`${API_BASE_URL}/machines/technicians`, { headers: authHeaders(token) });
  return parseResponse<UserPublic[]>(res);
}

export async function listWorkOrders(token: string): Promise<WorkOrderPublic[]> {
  const res = await fetch(`${API_BASE_URL}/work-orders`, { headers: authHeaders(token) });
  return parseResponse<WorkOrderPublic[]>(res);
}

export async function createWorkOrder(
  token: string,
  body: Record<string, unknown>
): Promise<WorkOrderCreateResponse> {
  const res = await fetch(`${API_BASE_URL}/work-orders`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<WorkOrderCreateResponse>(res);
}

export async function postWorkOrderAction(
  token: string,
  workOrderId: string,
  action: "clarify" | "submit" | "review" | "assign" | "accept" | "progress" | "complete" | "verify",
  body?: Record<string, unknown>
): Promise<WorkOrderPublic> {
  const res = await fetch(`${API_BASE_URL}/work-orders/${workOrderId}/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: body ? JSON.stringify(body) : undefined,
  });
  return parseResponse<WorkOrderPublic>(res);
}

export async function createMachine(
  token: string,
  body: Record<string, unknown>
): Promise<MachinePublic> {
  const res = await fetch(`${API_BASE_URL}/machines`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<MachinePublic>(res);
}

export async function correctTranscript(
  token: string,
  workOrderId: string,
  transcriptCorrected: string
): Promise<WorkOrderPublic> {
  const res = await fetch(`${API_BASE_URL}/work-orders/${workOrderId}/transcript`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ transcript_corrected: transcriptCorrected }),
  });
  return parseResponse<WorkOrderPublic>(res);
}

export async function listAuditEvents(token: string, limit = 50): Promise<AuditEventPublic[]> {
  const res = await fetch(`${API_BASE_URL}/audit-events?limit=${limit}`, {
    headers: authHeaders(token),
  });
  return parseResponse<AuditEventPublic[]>(res);
}

export async function getOperationalSummary(token: string): Promise<OperationalSummary> {
  const res = await fetch(`${API_BASE_URL}/analytics/summary`, { headers: authHeaders(token) });
  return parseResponse<OperationalSummary>(res);
}

export async function generateShiftBriefing(
  token: string,
  languageCode: string,
  includeAudio = true
): Promise<ShiftBriefingResponse> {
  const res = await fetch(`${API_BASE_URL}/analytics/shift-briefing`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ language_code: languageCode, include_audio: includeAudio }),
  });
  return parseResponse<ShiftBriefingResponse>(res);
}

export async function downloadMaintenanceCsv(token: string, machineId?: string): Promise<void> {
  const query = machineId ? `?machine_id=${encodeURIComponent(machineId)}` : "";
  const res = await fetch(`${API_BASE_URL}/analytics/export-csv${query}`, {
    headers: authHeaders(token),
  });
  if (!res.ok) {
    throw new Error(`CSV export failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `factorypilot-history-${machineId ?? "all"}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function runSarvamSmokeTest(): Promise<SmokeTestResponse> {
  const res = await fetch(`${API_BASE_URL}/ai/smoke-test`, {
    method: "POST",
    headers: { Accept: "application/json" },
  });
  return parseResponse<SmokeTestResponse>(res);
}

export async function extractBreakdown(
  reportText: string,
  knownMachines: string[]
): Promise<ExtractionResponse> {
  const res = await fetch(`${API_BASE_URL}/ai/extract`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ report_text: reportText, known_machines: knownMachines }),
  });
  return parseResponse<ExtractionResponse>(res);
}

export async function transcribeAudio(
  file: File,
  mode = "codemix",
  keyterms = "CNC-04, VMC-02, spindle, coolant, PLC",
  languageCode?: string
): Promise<TranscriptionResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("mode", mode);
  form.append("keyterms", keyterms);
  if (languageCode) {
    form.append("language_code", languageCode);
  }
  const res = await fetch(`${API_BASE_URL}/ai/transcribe`, {
    method: "POST",
    body: form,
  });
  return parseResponse<TranscriptionResponse>(res);
}

export async function speakConfirmation(
  text: string,
  languageCode: string
): Promise<SpeakResponse> {
  const res = await fetch(`${API_BASE_URL}/ai/speak`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({
      text,
      language_code: languageCode,
      output_audio_codec: "wav",
    }),
  });
  return parseResponse<SpeakResponse>(res);
}
