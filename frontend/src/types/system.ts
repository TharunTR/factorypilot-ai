export type UserRole = "OPERATOR" | "SUPERVISOR" | "TECHNICIAN" | "FACTORY_ADMIN";

export interface UserPublic {
  id: string;
  factory_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  preferred_language: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: UserPublic;
}

export interface MachinePublic {
  id: string;
  factory_id: string;
  machine_code: string;
  name: string;
  category: string;
  location_zone: string;
  status: string;
  keyterms: string[];
  downtime_cost_per_hour_inr: number | null;
  open_work_order_count: number;
  total_work_order_count: number;
  created_at: string;
}

export interface SystemStatus {
  service: string;
  version: string;
  phase: string;
  storage_mode: string;
  sarvam_configured: boolean;
  models: {
    stt: string;
    llm: string;
    tts: string;
    vision?: string;
    embeddings?: string;
    translate?: string;
    prism?: string;
  };
}

export interface ReadinessStatus {
  status: string;
  storage_mode: string;
  database: string;
  sarvam_configured: boolean;
}

export interface BreakdownExtraction {
  machine_code_candidate: string | null;
  reported_symptoms: string[];
  reported_operating_status: string;
  context_notes: string | null;
  proposed_priority: string;
  missing_fields: string[];
  clarification_questions: string[];
  uncertainty_flags: string[];
}

export interface ExtractionResponse {
  extraction: BreakdownExtraction;
  requires_clarification: boolean;
  model: string;
  request_id: string | null;
  latency_ms: number;
  cache_hit: boolean;
  ai_notice: string;
}

export interface TranscriptionResponse {
  transcript: string;
  language_code: string | null;
  language_probability: number | null;
  mode: string;
  model: string;
  request_id: string | null;
  latency_ms: number;
  cache_hit: boolean;
}

export interface SpeakResponse {
  text: string;
  language_code: string;
  model: string;
  output_audio_codec: string;
  audio_base64: string | null;
  request_id: string | null;
  latency_ms: number;
  cache_hit: boolean;
  fallback_used: boolean;
  fallback_reason: string | null;
}

export interface ProductCheckResult {
  product: string;
  model: string;
  ok: boolean;
  latency_ms: number | null;
  request_id: string | null;
  detail: string;
}

export interface SmokeTestResponse {
  sarvam_configured: boolean;
  overall_ok: boolean;
  results: ProductCheckResult[];
}

export interface DowntimeMetrics {
  response_minutes: number | null;
  repair_minutes: number | null;
  total_downtime_minutes: number | null;
  configured_hourly_rate_inr: number | null;
  estimated_downtime_cost_inr: number | null;
  estimation_note: string;
}

export interface StatusHistoryEntry {
  previous_status: string | null;
  new_status: string;
  actor_id: string;
  actor_name: string;
  actor_role: UserRole;
  reason: string;
  timestamp: string;
}

export interface PrismQuestionResult {
  choice: string;
  confidence: number;
  probabilities: Record<string, number>;
}

export interface PrismClassifyResponse {
  incident_type: PrismQuestionResult;
  review_queue: PrismQuestionResult;
  model: string;
  latency_ms: number;
  cache_hit: boolean;
  safety_notice: string;
}

export interface TranslateResponse {
  translated_text: string;
  source_language_code: string | null;
  target_language_code: string;
  mode: string;
  model: string;
  request_id: string | null;
  latency_ms: number;
  cache_hit: boolean;
}

export interface SemanticSearchHit {
  source_type: "work_order" | "manual";
  source_id: string;
  title: string;
  machine_code: string | null;
  snippet: string;
  score: number;
}

export interface SemanticSearchResponse {
  query: string;
  model: string;
  hits: SemanticSearchHit[];
  indexed_documents: number;
  latency_ms: number;
  fallback_used: boolean;
  note: string | null;
}

export interface ManualDocumentPublic {
  id: string;
  factory_id: string;
  machine_id: string | null;
  machine_code: string | null;
  filename: string;
  mode: "parse" | "extract";
  job_id: string | null;
  status: string;
  model: string;
  extracted_text: string | null;
  extracted_data: Record<string, unknown> | null;
  chunk_count: number;
  error_detail: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkOrderPublic {
  id: string;
  factory_id: string;
  machine_id: string | null;
  machine_code: string | null;
  reporter_id: string;
  reporter_name: string;
  idempotency_key: string;
  status: string;
  input_mode: "TEXT" | "VOICE";
  original_report_text: string;
  original_language: string;
  transcript_raw: string | null;
  transcript_corrected: string | null;
  reported_symptoms: string[];
  reported_operating_status: string;
  proposed_priority: string;
  extraction_status: string;
  ai_extracted: BreakdownExtraction | null;
  prism_classification?: PrismClassifyResponse | null;
  missing_fields: string[];
  clarification_questions: string[];
  uncertainty_flags: string[];
  duplicate_open_work_order_ids: string[];
  recent_machine_history_count: number;
  assigned_technician_id: string | null;
  assigned_technician_name: string | null;
  work_performed_summary: string | null;
  verification_notes: string | null;
  created_at: string;
  closed_at: string | null;
  downtime: DowntimeMetrics;
  status_history: StatusHistoryEntry[];
}

export interface WorkOrderCreateResponse {
  work_order: WorkOrderPublic;
  duplicate_submission_prevented: boolean;
  open_issue_warning: string | null;
}

export interface AIUsageSummary {
  live_calls: Record<string, number>;
  cache_hits: Record<string, number>;
  failed_calls: Record<string, number>;
  total_live_calls: number;
  total_cache_hits: number;
  cache_hit_rate_percent: number;
  tts_characters_saved_by_cache: number;
  llm_input_chars_saved_by_cache: number;
  stt_bytes_saved_by_cache: number;
  duplicate_submissions_prevented: number;
  cache_entries: number;
}

export interface AuditEventPublic {
  id: string;
  factory_id: string;
  actor_id: string;
  actor_role: UserRole;
  event_type: string;
  entity_type: string;
  entity_id: string;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface ClarificationItem {
  question: string;
  answer: string;
}

export interface ShiftBriefingResponse {
  summary_text: string;
  language_code: string;
  snapshot: Record<string, unknown>;
  llm_model: string;
  llm_fallback_used: boolean;
  llm_cache_hit: boolean;
  llm_latency_ms: number;
  audio_base64: string | null;
  audio_codec: string;
  tts_fallback_used: boolean;
  tts_cache_hit: boolean;
  tts_latency_ms: number;
}

export interface OperationalSummary {
  total_work_orders: number;
  by_status: Record<string, number>;
  duplicate_submissions_prevented: number;
  repeat_issue_machines: Array<{
    machine_id: string;
    machine_code: string;
    work_order_count: number;
  }>;
  total_measured_downtime_minutes: number;
  estimated_downtime_cost_inr: number | null;
  machines_with_cost_rate: number;
  total_machines: number;
  ai_usage: AIUsageSummary;
  note: string;
}

// ---- Structured Manufacturing Intelligence (5 capabilities) ----

export interface DepartmentImpactView {
  department:
    | "maintenance"
    | "inventory"
    | "procurement"
    | "production"
    | "finance"
    | "customer_operations";
  label: string;
  status: "CRITICAL" | "AT_RISK" | "ATTENTION" | "NORMAL";
  headline: string;
  metrics: Record<string, unknown>;
  items: string[];
}

export interface ConnectedImpactReport {
  factory_id: string;
  overall_risk_level: string;
  machine_filter: string | null;
  departments: DepartmentImpactView[];
  chain_count: number;
  recommended_actions: string[];
  note: string;
}

export interface WarningSignal {
  id: string;
  machine_id: string;
  machine_code: string;
  signal_type:
    | "RECURRING_BREAKDOWNS"
    | "SHORTENING_INTERVAL"
    | "REPEATED_PART_CONSUMPTION"
    | "RECURRING_CATEGORY";
  severity: "HIGH" | "MEDIUM" | "LOW";
  title: string;
  evidence: string[];
  recommendation: string;
}

export interface EarlyWarningReport {
  factory_id: string;
  total_signals: number;
  machines_flagged: string[];
  signals: WarningSignal[];
  methodology_note: string;
}

export interface FactoryMemoryHit {
  source_type: "work_order" | "repair_note" | "manual" | "spare_part";
  source_id: string;
  title: string;
  machine_code: string | null;
  snippet: string;
  resolution_summary: string | null;
  parts_used: string[];
  score: number;
}

export interface FactoryMemoryResponse {
  question: string;
  model: string;
  indexed_records: number;
  hits: FactoryMemoryHit[];
  synthesized_answer: string;
  fallback_used: boolean;
  latency_ms: number;
  note: string;
}

export interface ScenarioOption {
  option_id: "wait_existing_supplier" | "alternative_supplier" | "reroute_machine";
  title: string;
  expected_downtime_hours: number | null;
  estimated_downtime_cost_inr: number | null;
  estimated_purchase_cost_inr: number;
  estimated_additional_cost_inr: number;
  estimated_total_cost_inr: number | null;
  schedule_impact: string;
  assumptions: string[];
  available: boolean;
}

export interface SimulatorResponse {
  machine_code: string | null;
  sku: string | null;
  hourly_rate_inr: number | null;
  hourly_rate_source: string;
  scenarios: ScenarioOption[];
  recommended_option_id: string | null;
  recommendation_reason: string;
  missing_assumptions: string[];
  disclaimer: string;
}

export interface CopilotResponse {
  query: string;
  intent: string;
  tool_used: string;
  language_code: string;
  answer_text: string;
  data: Record<string, unknown>;
  sources: string[];
  llm_model: string;
  llm_fallback_used: boolean;
  llm_latency_ms: number;
  audio_base64: string | null;
  audio_codec: string;
  tts_fallback_used: boolean;
  tts_latency_ms: number;
  safety_notice: string;
}

export interface DispatchMessage {
  kind: "vendor_rfq" | "customer_delay_notice" | "shift_handover";
  title: string;
  channel_hint: string;
  language_code: string;
  body_text: string;
  translated_by: string;
  source_refs: string[];
  requires_human_approval: boolean;
}

export interface ActionPackResponse {
  factory_id: string;
  machine_filter: string | null;
  language_code: string;
  messages: DispatchMessage[];
  audio_base64: string | null;
  audio_codec: string;
  tts_fallback_used: boolean;
  safety_notice: string;
}

// ---- Production Recovery, Quality Holds, Unified Ops, Knowledge & Warnings ----

export interface RecoveryBlocker {
  id: string;
  category: "MATERIAL" | "TOOLING" | "INSPECTION" | "OPERATOR" | "APPROVAL" | "OTHER";
  description: string;
  owner_name: string;
  owner_role: string;
  status: "OPEN" | "RESOLVED";
  resolution_note: string;
  created_at: string;
  resolved_at: string | null;
}

export interface ProductionRecoveryRecord {
  id: string;
  factory_id: string;
  work_order_id: string;
  machine_id: string | null;
  machine_code: string | null;
  affected_job_codes: string[];
  status: "AWAITING_REPAIR" | "BLOCKED_AFTER_REPAIR" | "PRODUCTION_RESUMED";
  breakdown_reported_at: string;
  repair_completed_at: string | null;
  production_resumed_at: string | null;
  repair_duration_minutes: number | null;
  post_repair_recovery_delay_minutes: number | null;
  total_breakdown_to_recovery_minutes: number | null;
  open_blocker_count: number;
  blockers: RecoveryBlocker[];
  notes: string;
}

export interface QualityDocItem {
  doc_name: string;
  completed: boolean;
  reference_note: string;
}

export interface QualityHoldRecord {
  id: string;
  factory_id: string;
  job_code: string;
  product_name: string;
  hold_reason: string;
  status: "HOLD" | "READY_FOR_RELEASE" | "RELEASED";
  inspected_qty: number;
  accepted_qty: number;
  rework_qty: number;
  rejected_qty: number;
  docs: QualityDocItem[];
  missing_docs: string[];
  inspection_notes: string;
  held_by: string;
  released_by: string | null;
  release_notes: string | null;
  created_at: string;
  released_at: string | null;
}

export interface MachineOpsStatus {
  machine_id: string;
  machine_code: string;
  name: string;
  operational_status: string;
  availability_status: "RUNNING" | "DOWN_MAINTENANCE" | "BLOCKED_RECOVERY";
  open_work_orders: number;
  active_recovery_blockers: number;
  active_quality_holds: number;
  planned_minutes: number;
  measured_downtime_minutes: number;
  actual_available_minutes: number;
  availability_percent: number | null;
  evidence_ids: string[];
}

export interface UnifiedOpsReport {
  factory_id: string;
  planned_minutes_per_machine: number;
  machines: MachineOpsStatus[];
  recurring_stoppage_categories: Array<{ category: string; count: number }>;
  total_open_blockers: number;
  total_quality_holds_active: number;
  total_operator_warnings: number;
  avg_post_repair_delay_minutes: number | null;
  evidence_summary: string[];
  note: string;
}

export interface KnowledgeInvestigateResponse {
  symptom_query: string;
  machine_code: string | null;
  repeated_failure_count: number;
  previous_corrective_actions: string[];
  manual_references: string[];
  evidence_ids: string[];
  hits: FactoryMemoryHit[];
  investigation_summary: string;
  llm_model: string;
  fallback_used: boolean;
  note: string;
}

export interface OperatorObservationRecord {
  id: string;
  factory_id: string;
  machine_id: string;
  machine_code: string;
  reporter_id: string;
  reporter_name: string;
  observation_type: "SOUND" | "VIBRATION" | "TEMPERATURE" | "PERFORMANCE" | "LEAK" | "OTHER";
  symptom_text: string;
  input_mode: "TEXT" | "VOICE";
  language_code: string;
  perceived_severity: "LOW" | "MEDIUM" | "HIGH";
  pattern_count_on_machine: number;
  pattern_alert: boolean;
  related_historical_wo_ids: string[];
  linked_work_order_id: string | null;
  observed_at: string;
}

export interface OperationalWarningsResponse {
  factory_id: string;
  total_observations: number;
  pattern_alerts: string[];
  observations: OperatorObservationRecord[];
  methodology_note: string;
}
