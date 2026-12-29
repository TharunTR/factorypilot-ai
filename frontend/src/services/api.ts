import type {
  ActionPackResponse,
  AIUsageSummary,
  AuditEventPublic,
  ConnectedImpactReport,
  CopilotResponse,
  EarlyWarningReport,
  ExtractionResponse,
  FactoryMemoryResponse,
  KnowledgeInvestigateResponse,
  LoginResponse,
  MachinePublic,
  ManualDocumentPublic,
  OperationalSummary,
  OperationalWarningsResponse,
  OperatorObservationRecord,
  PrismClassifyResponse,
  ProductionRecoveryRecord,
  QualityDocItem,
  QualityHoldRecord,
  ReadinessStatus,
  SemanticSearchResponse,
  ShiftBriefingResponse,
  SimulatorResponse,
  SmokeTestResponse,
  SpeakResponse,
  SystemStatus,
  TranscriptionResponse,
  TranslateResponse,
  UnifiedOpsReport,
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

export async function getAIUsage(token: string): Promise<AIUsageSummary> {
  const res = await fetch(`${API_BASE_URL}/ai/usage`, {
    headers: { Accept: "application/json", ...authHeaders(token) },
  });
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

export async function listManuals(token: string): Promise<ManualDocumentPublic[]> {
  const res = await fetch(`${API_BASE_URL}/intel/manuals`, { headers: authHeaders(token) });
  return parseResponse<ManualDocumentPublic[]>(res);
}

export async function uploadManual(
  token: string,
  file: File,
  mode: "extract" | "parse",
  machineId?: string
): Promise<ManualDocumentPublic> {
  const form = new FormData();
  form.append("file", file);
  form.append("mode", mode);
  if (machineId) form.append("machine_id", machineId);
  const res = await fetch(`${API_BASE_URL}/intel/manuals/upload`, {
    method: "POST",
    headers: authHeaders(token),
    body: form,
  });
  return parseResponse<ManualDocumentPublic>(res);
}

export async function refreshManual(
  token: string,
  docId: string
): Promise<ManualDocumentPublic> {
  const res = await fetch(`${API_BASE_URL}/intel/manuals/${docId}/refresh`, {
    headers: authHeaders(token),
  });
  return parseResponse<ManualDocumentPublic>(res);
}

export async function semanticSearch(
  token: string,
  query: string,
  machineId?: string,
  excludeWorkOrderId?: string
): Promise<SemanticSearchResponse> {
  const res = await fetch(`${API_BASE_URL}/intel/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      query,
      machine_id: machineId || null,
      exclude_work_order_id: excludeWorkOrderId || null,
      top_k: 5,
    }),
  });
  return parseResponse<SemanticSearchResponse>(res);
}

export async function translateOperationalText(
  token: string,
  text: string,
  targetLanguageCode: string,
  mode: "formal" | "modern-colloquial" | "code-mixed" = "modern-colloquial"
): Promise<TranslateResponse> {
  const res = await fetch(`${API_BASE_URL}/intel/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      text,
      source_language_code: "auto",
      target_language_code: targetLanguageCode,
      mode,
    }),
  });
  return parseResponse<TranslateResponse>(res);
}

export async function classifyIncident(
  token: string,
  text: string
): Promise<PrismClassifyResponse> {
  const res = await fetch(`${API_BASE_URL}/intel/classify`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ text }),
  });
  return parseResponse<PrismClassifyResponse>(res);
}

// ---- Executive Operations Intelligence (Inflation, Inventory, Customer Trends) ----

export async function getInflationSummary(token: string) {
  const res = await fetch(`${API_BASE_URL}/ops/inflation`, { headers: authHeaders(token) });
  return parseResponse<Record<string, unknown>>(res);
}

export async function addCostLine(token: string, body: Record<string, unknown>) {
  const res = await fetch(`${API_BASE_URL}/ops/inflation/items`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<Record<string, unknown>>(res);
}

export async function getInventoryOverview(token: string) {
  const res = await fetch(`${API_BASE_URL}/ops/inventory`, { headers: authHeaders(token) });
  return parseResponse<Record<string, unknown>>(res);
}

export async function addInventoryItem(token: string, body: Record<string, unknown>) {
  const res = await fetch(`${API_BASE_URL}/ops/inventory/items`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<Record<string, unknown>>(res);
}

export async function getTrendsSummary(token: string) {
  const res = await fetch(`${API_BASE_URL}/ops/trends`, { headers: authHeaders(token) });
  return parseResponse<Record<string, unknown>>(res);
}

export async function addCustomerFeedback(token: string, body: Record<string, unknown>) {
  const res = await fetch(`${API_BASE_URL}/ops/trends/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<Record<string, unknown>>(res);
}

export async function getExecutiveInsight(
  token: string,
  pillar: "inflation" | "inventory" | "trends",
  languageCode = "en-IN"
) {
  const res = await fetch(`${API_BASE_URL}/ops/insight`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ pillar, language_code: languageCode }),
  });
  return parseResponse<{
    pillar: string;
    insight_text: string;
    model: string;
    fallback_used: boolean;
    latency_ms: number;
  }>(res);
}

export async function seedExecutiveDemoData(token: string) {
  const res = await fetch(`${API_BASE_URL}/ops/seed-demo`, {
    method: "POST",
    headers: authHeaders(token),
  });
  return parseResponse<Record<string, unknown>>(res);
}

export async function getCommandCenter(token: string) {
  const res = await fetch(`${API_BASE_URL}/command-center`, {
    headers: authHeaders(token),
  });
  return parseResponse<Record<string, any>>(res);
}

// ---- Structured Manufacturing Intelligence (5 capabilities) ----

export async function getConnectedImpactReport(
  token: string,
  machineCode?: string
): Promise<ConnectedImpactReport> {
  const q = machineCode ? `?machine_code=${encodeURIComponent(machineCode)}` : "";
  const res = await fetch(`${API_BASE_URL}/mfg-intel/impact-report${q}`, {
    headers: authHeaders(token),
  });
  return parseResponse<ConnectedImpactReport>(res);
}

export async function getEarlyWarnings(
  token: string,
  repeatThreshold = 2
): Promise<EarlyWarningReport> {
  const res = await fetch(
    `${API_BASE_URL}/mfg-intel/early-warnings?repeat_threshold=${repeatThreshold}`,
    { headers: authHeaders(token) }
  );
  return parseResponse<EarlyWarningReport>(res);
}

export async function askFactoryMemory(
  token: string,
  question: string,
  machineId?: string
): Promise<FactoryMemoryResponse> {
  const res = await fetch(`${API_BASE_URL}/mfg-intel/memory/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ question, machine_id: machineId || null, top_k: 6 }),
  });
  return parseResponse<FactoryMemoryResponse>(res);
}

export async function simulateCostConsequences(
  token: string,
  body: Record<string, unknown>
): Promise<SimulatorResponse> {
  const res = await fetch(`${API_BASE_URL}/mfg-intel/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<SimulatorResponse>(res);
}

export async function askFactoryCopilot(
  token: string,
  query: string,
  languageCode: "en-IN" | "hi-IN" | "kn-IN",
  includeAudio = false
): Promise<CopilotResponse> {
  const res = await fetch(`${API_BASE_URL}/mfg-intel/copilot`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      query,
      language_code: languageCode,
      include_audio: includeAudio,
    }),
  });
  return parseResponse<CopilotResponse>(res);
}

export async function generateActionPack(
  token: string,
  languageCode: "en-IN" | "hi-IN" | "kn-IN",
  machineCode?: string,
  includeAudio = false
): Promise<ActionPackResponse> {
  const res = await fetch(`${API_BASE_URL}/mfg-intel/action-pack`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      language_code: languageCode,
      machine_code: machineCode || null,
      include_audio: includeAudio,
      use_translation: true,
    }),
  });
  return parseResponse<ActionPackResponse>(res);
}

// ---- Production Recovery, Quality Holds, Unified Ops, Knowledge & Warnings ----

export async function listRecoveryRecords(token: string): Promise<ProductionRecoveryRecord[]> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/recovery`, {
    headers: authHeaders(token),
  });
  return parseResponse<ProductionRecoveryRecord[]>(res);
}

export async function createRecoveryRecord(
  token: string,
  body: Record<string, unknown>
): Promise<ProductionRecoveryRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/recovery`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<ProductionRecoveryRecord>(res);
}

export async function addRecoveryBlocker(
  token: string,
  recoveryId: string,
  body: Record<string, unknown>
): Promise<ProductionRecoveryRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/recovery/${recoveryId}/blockers`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<ProductionRecoveryRecord>(res);
}

export async function updateRecoveryBlocker(
  token: string,
  recoveryId: string,
  blockerId: string,
  status: "OPEN" | "RESOLVED",
  resolutionNote = ""
): Promise<ProductionRecoveryRecord> {
  const res = await fetch(
    `${API_BASE_URL}/ops-recovery/recovery/${recoveryId}/blockers/${blockerId}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders(token) },
      body: JSON.stringify({ status, resolution_note: resolutionNote }),
    }
  );
  return parseResponse<ProductionRecoveryRecord>(res);
}

export async function resumeRecoveryProduction(
  token: string,
  recoveryId: string,
  notes = "",
  force = false
): Promise<ProductionRecoveryRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/recovery/${recoveryId}/resume`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ notes, force_resume_with_open_blockers: force }),
  });
  return parseResponse<ProductionRecoveryRecord>(res);
}

export async function listQualityHolds(token: string): Promise<QualityHoldRecord[]> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/quality-holds`, {
    headers: authHeaders(token),
  });
  return parseResponse<QualityHoldRecord[]>(res);
}

export async function createQualityHold(
  token: string,
  body: Record<string, unknown>
): Promise<QualityHoldRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/quality-holds`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<QualityHoldRecord>(res);
}

export async function updateQualityHoldDocs(
  token: string,
  holdId: string,
  docs: QualityDocItem[]
): Promise<QualityHoldRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/quality-holds/${holdId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ docs }),
  });
  return parseResponse<QualityHoldRecord>(res);
}

export async function releaseQualityHold(
  token: string,
  holdId: string,
  releaseNotes: string
): Promise<QualityHoldRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/quality-holds/${holdId}/release`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({ release_notes: releaseNotes }),
  });
  return parseResponse<QualityHoldRecord>(res);
}

export async function getUnifiedOpsReport(
  token: string,
  plannedMinutes = 480
): Promise<UnifiedOpsReport> {
  const res = await fetch(
    `${API_BASE_URL}/ops-recovery/unified-report?planned_minutes_per_machine=${plannedMinutes}`,
    { headers: authHeaders(token) }
  );
  return parseResponse<UnifiedOpsReport>(res);
}

export async function investigateKnowledge(
  token: string,
  symptomQuery: string,
  machineId?: string,
  languageCode: "en-IN" | "hi-IN" | "kn-IN" = "en-IN"
): Promise<KnowledgeInvestigateResponse> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/knowledge-investigate`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      symptom_query: symptomQuery,
      machine_id: machineId || null,
      language_code: languageCode,
    }),
  });
  return parseResponse<KnowledgeInvestigateResponse>(res);
}

export async function listObservations(token: string): Promise<OperationalWarningsResponse> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/observations`, {
    headers: authHeaders(token),
  });
  return parseResponse<OperationalWarningsResponse>(res);
}

export async function createObservation(
  token: string,
  body: Record<string, unknown>
): Promise<OperatorObservationRecord> {
  const res = await fetch(`${API_BASE_URL}/ops-recovery/observations`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(body),
  });
  return parseResponse<OperatorObservationRecord>(res);
}

export async function createInspectionFromObservation(
  token: string,
  obsId: string
): Promise<WorkOrderPublic> {
  const res = await fetch(
    `${API_BASE_URL}/ops-recovery/observations/${obsId}/create-inspection`,
    { method: "POST", headers: authHeaders(token) }
  );
  return parseResponse<WorkOrderPublic>(res);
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

export async function runSarvamSmokeTest(token: string): Promise<SmokeTestResponse> {
  const res = await fetch(`${API_BASE_URL}/ai/smoke-test`, {
    method: "POST",
    headers: { Accept: "application/json", ...authHeaders(token) },
  });
  return parseResponse<SmokeTestResponse>(res);
}

export async function extractBreakdown(
  token: string,
  reportText: string,
  knownMachines: string[]
): Promise<ExtractionResponse> {
  const res = await fetch(`${API_BASE_URL}/ai/extract`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json", ...authHeaders(token) },
    body: JSON.stringify({ report_text: reportText, known_machines: knownMachines }),
  });
  return parseResponse<ExtractionResponse>(res);
}

export async function transcribeAudio(
  token: string,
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
    headers: authHeaders(token),
    body: form,
  });
  return parseResponse<TranscriptionResponse>(res);
}

export async function speakConfirmation(
  token: string,
  text: string,
  languageCode: string
): Promise<SpeakResponse> {
  const res = await fetch(`${API_BASE_URL}/ai/speak`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      text,
      language_code: languageCode,
      output_audio_codec: "wav",
    }),
  });
  return parseResponse<SpeakResponse>(res);
}
