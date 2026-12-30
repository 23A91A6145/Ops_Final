export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonValue[] | { [key: string]: JsonValue };

export type AppRoute =
  | "home"
  | "mission"
  | "projects"
  | "workspace"
  | "session"
  | "agents"
  | "quota"
  | "models"
  | "providers"
  | "benchmarks"
  | "research"
  | "router"
  | "planner"
  | "insights"
  | "memory"
  | "workflows"
  | "extensions"
  | "settings"
  | "security"
  | "onboarding";

export type ThemeName =
  | "obsidian"
  | "aurora"
  | "midnight"
  | "graphite"
  | "ember"
  | "daylight";

export const DEFAULT_THEME: ThemeName = "obsidian";

export const THEMES: readonly ThemeName[] = [
  "obsidian",
  "aurora",
  "midnight",
  "graphite",
  "ember",
  "daylight",
];

export type Role = "viewer" | "developer" | "admin" | "owner";

export const ROLE_ORDER: readonly Role[] = ["viewer", "developer", "admin", "owner"];

export interface User {
  id: string;
  email: string;
  is_admin: boolean;
  role: Role;
  workspace_id: string | null;
  email_verified: boolean;
}

export interface WorkspaceMember {
  id: string;
  email: string;
  role: Role;
  workspace_id: string | null;
  email_verified: boolean;
  created_at?: string;
}

export interface AuditEvent {
  id: string;
  workspace_id: string;
  actor_id: string | null;
  action: string;
  target: string | null;
  metadata: Record<string, JsonValue>;
  created_at: number;
}

export interface TokenDelivery {
  sent: boolean;
  expires_at: number | null;
  token?: string;
  delivery?: string;
  verified?: boolean;
}

export interface MemberRoleRequest {
  role: Role;
}

export interface InviteRequest {
  email: string;
  password: string;
  role: Role;
}

export interface AuthStatus {
  enabled: boolean;
  has_users: boolean;
  signed_in: boolean;
  user: User | null;
}

export interface SessionInfo {
  user: User | null;
  csrf: string | null;
  expires_at: number | null;
  onboarding: Record<string, JsonValue>;
  settings: Record<string, JsonValue>;
  members: WorkspaceMember[];
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResult {
  user: User;
  csrf: string;
  expires_at: number;
  onboarding?: Record<string, JsonValue>;
}

export interface ProviderRow {
  id?: string;
  name?: string;
  enabled: boolean;
  kind: string;
  free?: boolean;
  free_only?: boolean;
  base_url?: string;
  models?: string[];
  key_present: boolean;
  key_required?: boolean;
  capabilities?: Record<string, boolean>;
  health: Record<string, JsonValue> | null;
}

export interface ApiPage<T> {
  items: T[];
  next_cursor: string | null;
  limit: number;
  total: number;
}

export interface ProviderSummary {
  id: string;
  kind: string;
  enabled: boolean;
  free: boolean;
  model_count: number;
  capabilities: Record<string, boolean>;
}

export interface ModelSummary {
  id: string;
  provider: string;
  context_window: number | null;
  tools: boolean;
  free: boolean;
  price_in: number | null;
  price_out: number | null;
  capabilities: Record<string, boolean>;
}

export interface ProviderCheckResponse {
  provider: string;
  enabled: boolean;
  key_present: boolean;
  capabilities: Record<string, boolean>;
  health?: Record<string, JsonValue> | null;
  checked: string;
  live: boolean;
  note: string;
  is_estimate: boolean;
  status?: string;
  error_kind?: string;
  message?: string;
  model_count?: number;
  models_written?: number;
  models?: string[];
}

export interface ResearchRequest {
  query: string;
  url: string;
}

export interface ResearchSnippet {
  url: string;
  fetched_at: string;
  text: string;
}

export interface ResearchResponse {
  query: string;
  snippets: ResearchSnippet[];
  blocked: string[];
  removed_lines: number;
  cached: boolean;
  summary: string;
}

export interface PlanRequest {
  task: string;
  deadline: string;
  task_type?: string;
  project_root?: string;
  private?: boolean;
  session_id?: string;
  allow_paid?: boolean;
}

export interface PlanStepEstimate {
  id: string;
  type: string;
  title: string;
  tokens_p50: number;
  tokens_p90: number;
  seconds_p50: number;
  seconds_p90: number;
  risk: string;
  basis: string;
  samples: number;
  confidence: string;
  is_estimate: boolean;
}

export interface PlanAssignment {
  step_id: string;
  step_type: string;
  title: string;
  provider: string;
  model: string;
  start: number;
  finish: number;
  start_iso: string;
  finish_iso: string;
  tokens: number;
  cost_usd: number;
  paid: boolean;
  waited_seconds: number;
  risk: string;
  reason: string;
  is_estimate: boolean;
}

export interface PlanRisk {
  code: string;
  severity: string;
  message: string;
}

export interface PlanResponse {
  task: string;
  now: number;
  deadline: number;
  deadline_iso: string;
  schedule: PlanAssignment[];
  estimates: PlanStepEstimate[];
  eta_p50: number;
  eta_p90: number;
  eta_p50_iso: string;
  eta_p90_iso: string;
  confidence: number;
  confidence_label: string;
  risks: PlanRisk[];
  needs_paid: boolean;
  feasible: boolean;
  options: string[];
  is_estimate: boolean;
  summary: string;
}

export interface AnalyticsResponse {
  schema?: string;
  generated_at?: string;
  days: number;
  totals: {
    requests?: number;
    verified_attempts?: number;
    switches?: number;
    models?: number;
    [key: string]: JsonValue | undefined;
  };
  success_by_task_model: Array<{
    task_type: string;
    model: string;
    attempts: number;
    successes: number;
    success_rate: number | null;
  }>;
  switches_over_time: Array<{
    date: string;
    requests?: number;
    switches?: number;
    sessions?: number;
    [key: string]: JsonValue | undefined;
  }>;
  quota_utilisation: Array<{
    provider: string;
    model: string;
    requests_used: number;
    requests_limit: number | null;
    utilisation: number | null;
    available: boolean;
    is_estimate?: boolean;
  }>;
  savings: Record<string, JsonValue>;
  eta_accuracy: {
    samples: number;
    mean_absolute_error_minutes: number | null;
    note?: string;
    is_estimate?: boolean;
  };
  forecasts?: Array<Record<string, JsonValue>>;
  is_estimate?: boolean;
}

export interface ReportsResponse {
  days: number;
  gate?: Record<string, JsonValue>;
  savings: Record<string, JsonValue>;
  forecasts?: Array<Record<string, JsonValue>>;
  quotas?: Array<Record<string, JsonValue>>;
  calibration?: {
    metrics?: Record<string, JsonValue>;
    bins?: Array<Record<string, JsonValue>>;
    method?: string;
    [key: string]: JsonValue | undefined;
  };
  provenance?: {
    stale?: Record<string, JsonValue>;
    note?: string;
  };
  is_estimate?: boolean;
}

export interface ExportPreviewResponse {
  schema: string;
  generated_at: string;
  opt_in: boolean;
  is_estimate: boolean;
  days: number;
  totals: Record<string, JsonValue>;
  success_by_task_model: Array<Record<string, JsonValue>>;
  switches_over_time: Array<Record<string, JsonValue>>;
  quota_utilisation: Array<Record<string, JsonValue>>;
  savings: Record<string, JsonValue>;
  eta_accuracy: Record<string, JsonValue>;
  redactions: string[];
}

export interface StudioSettings {
  settings: Record<string, JsonValue>;
  mode: string;
  gate: Record<string, JsonValue>;
  privacy: Record<string, JsonValue>;
  providers: ProviderRow[];
}
export interface AccountExportResponse {
  schema: string;
  generated_at: string;
  workspace_id: string;
  account: (User & { created_at?: number }) | null;
  preferences: {
    onboarding: Record<string, JsonValue>;
    settings: Record<string, JsonValue>;
  };
  projects: Array<Record<string, JsonValue>>;
  tasks: TaskRecord[];
  memory_entries: Array<Record<string, JsonValue>>;
  workflows: Array<Record<string, JsonValue>>;
  redactions: string[];
  is_estimate: boolean;
}


export type GateMode = "free_only" | "ask_before_paid" | "paid_allowed";

export type ConfidenceLabel = "high" | "medium" | "low" | "unknown";

export interface QuotaRow {
  provider: string;
  model: string;
  available: boolean;
  reason?: string | null;
  requests_used?: number | null;
  requests_limit?: number | null;
  tokens_used?: number | null;
  tokens_limit?: number | null;
  next_reset?: number | null;
  retry_at?: number | null;
  reset_rule?: string | null;
  source_url?: string | null;
  verified_on?: string | null;
  confidence?: ConfidenceLabel | string | null;
  is_estimate: boolean;
}

export interface ForecastRow {
  provider: string;
  model: string;
  kind: string;
  remaining?: number | null;
  exhausts_at?: number | null;
  confidence?: string | null;
  rate_per_hour?: number | null;
  eta_p50?: number | null;
  eta_p90?: number | null;
  probability_before_reset?: number | null;
  cold_start?: boolean;
  window_seconds?: number | null;
  is_estimate: boolean;
}

export interface CircuitRow {
  provider: string;
  model: string;
  failures: number;
  open_until: number | null;
  is_open: boolean;
  retry_in_seconds: number | null;
}

export interface LabResult {
  provider: string;
  model: string;
  status: "ok" | "failed" | "blocked" | string;
  reason: string;
  latency_ms: number | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  output_chars: number;
  output_sha256: string | null;
  finish_reason: string | null;
  error_kind: string | null;
  measured: boolean;
  is_estimate: boolean;
}

export interface LabComparison {
  comparison_id: string;
  at: string;
  task_sha256: string;
  task_chars: number;
  session_id: string | null;
  workspace_id: string | null;
  mode: string;
  max_tokens: number;
  results: LabResult[];
  compared: number;
  measured: boolean;
  is_estimate: boolean;
  note?: string;
}

export interface RouterCompareRequest {
  task: string;
  models?: string[];
  max_tokens?: number;
  session_id?: string;
}

export interface RouterLabResponse {
  comparisons: LabComparison[];
  circuits: CircuitRow[];
  measured: boolean;
  is_estimate: boolean;
}

export interface OptimizerTaskRequest {
  task_description: string;
  tools?: Array<Record<string, unknown>>;
  expected_output_format?: string;
  modalities?: string[];
  user_preferences?: Record<string, unknown>;
  estimated_input_tokens?: number;
}

export interface OptimizerAlternative {
  category: string;
  confidence: number;
  reason: string;
}

export interface OptimizerClassification {
  category: string;
  task_type: string;
  confidence: number;
  complexity: number;
  context_requirement: string;
  reasoning_requirement: number;
  tool_requirement: number;
  structured_output_requirement: number;
  modality_requirement: string;
  estimated_input_tokens: number;
  estimated_output_tokens: number;
  latency_sensitivity: number;
  cost_sensitivity: number;
  reasons: string[];
  alternatives: OptimizerAlternative[];
}

export interface OptimizerMatchDetail {
  model_id: string;
  provider: string;
  eligible: boolean;
  match_score: number;
  exclusion_reasons: string[];
  context_fits: boolean;
  context_utilization: number;
}

export interface OptimizerMatchResponse {
  classification: OptimizerClassification;
  matches: string[];
  matches_detail: OptimizerMatchDetail[];
}

export interface OptimizerScoreComponents {
  task_suitability: number;
  capability_match: number;
  expected_quality: number;
  reliability: number;
  context_compatibility: number;
  tool_compatibility: number;
  latency_score: number;
  cost_score: number;
  quota_score: number;
  preference_score: number;
  unknown_penalty: number;
}

export interface OptimizerModelScore {
  model_id: string;
  provider: string;
  total_score: number;
  components: OptimizerScoreComponents;
  hard_requirements_met: boolean;
  explanation: string;
}

export interface OptimizerScoreResponse {
  classification: OptimizerClassification;
  scores: OptimizerModelScore[];
}

export interface OptimizerRouteMessage {
  role: string;
  content?: unknown;
  name?: string;
}

export interface OptimizerRouteRequest extends OptimizerTaskRequest {
  model_ids?: string[];
  policy?: string;
  preferred_model?: string;
  max_cost?: number;
  max_latency_ms?: number;
  allow_fallback?: boolean;
  max_fallback_attempts?: number;
  execute?: boolean;
  messages?: OptimizerRouteMessage[];
  max_tokens?: number;
  session_id?: string;
  request_id?: string;
}

export interface OptimizerRouteFailure {
  provider: string;
  model: string;
  kind: string;
  message: string;
}

export interface OptimizerRouteExecution {
  request_id: string;
  provider: string;
  model: string;
  provider_model: string;
  attempts: number;
  retries: number;
  switches: string[];
  usage: Record<string, unknown>;
  content: string | null;
  finish_reason: string | null;
  failures: OptimizerRouteFailure[];
}

export interface OptimizerRouteDecision {
  request_id?: string;
  selected_model: string | null;
  selected_provider: string | null;
  confidence: number;
  classification: OptimizerClassification;
  eligible_models: OptimizerModelScore[];
  excluded_models: Array<{
    model_id: string;
    provider: string;
    reasons: string[];
  }>;
  policy: string;
  fallback_used: boolean;
  fallback_reason: string | null;
  estimated_cost: number | null;
  estimated_latency_ms: number | null;
  quota_info: Record<string, unknown>;
  decision_timestamp: string;
  explanation: string;
  execution?: OptimizerRouteExecution | null;
}

export interface OptimizerEvaluationRequest {
  task_type?: string;
  model_ids?: string[];
  case_ids?: string[];
  live?: boolean;
}

export interface OptimizerEvaluationModel {
  model_id: string;
  provider: string;
}

export interface OptimizerEvaluationSummary {
  total_cases: number;
  models_evaluated: number;
  avg_success_rate: number;
  avg_correctness: number;
  avg_latency_ms: number | null;
  total_cost_usd: number | null;
  best_model?: string | null;
  [key: string]: unknown;
}

export interface OptimizerEvaluationResult {
  task_id: string;
  model_id: string;
  provider: string;
  success: boolean;
  correctness_score: number;
  tool_success: boolean;
  latency_ms: number;
  cost_usd: number | null;
  error_message: string | null;
  output_hash: string | null;
}

export interface OptimizerEvaluationRecord {
  eval_id: string;
  task_type: string;
  benchmark_version: string;
  status: string;
  live: boolean;
  models: OptimizerEvaluationModel[];
  summary: OptimizerEvaluationSummary | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
  result_count: number;
  workspace_id: string | null;
  user_id: string | null;
  results?: OptimizerEvaluationResult[];
  created_at_eval?: string;
}

export interface OptimizerEvaluationListResponse {
  evaluations: OptimizerEvaluationRecord[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface OptimizerEvaluationResultsResponse {
  eval_id: string;
  task_type: string;
  benchmark_version: string;
  status: string;
  summary: OptimizerEvaluationSummary | null;
  error: string | null;
  results: OptimizerEvaluationResult[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface OptimizerEvaluationListParams {
  limit?: number;
  offset?: number;
  status?: string;
  task_type?: string;
}

export interface Dashboard {
  mode?: GateMode | string;
  gate?: Record<string, unknown>;
  quotas?: QuotaRow[];
  forecasts?: ForecastRow[];
  circuits?: CircuitRow[];
  lab?: LabComparison[];
  providers?: ProviderRow[];
  decisions?: DecisionRecord[];
  savings?: Record<string, unknown>;
  is_estimate?: boolean;
  [key: string]: unknown;
}

export interface Health {
  status: string;
  [key: string]: JsonValue | undefined;
}

export interface VersionInfo {
  version: string;
  [key: string]: JsonValue | undefined;
}

export interface TaskPlanStep {
  title: string;
  detail?: string;
  estimate?: string;
}

export interface TaskRecord {
  task_id: string;
  text: string;
  project_root: string;
  status: string;
  created_at: string;
  deadline: string | null;
  mode: string | null;
  privacy: string | null;
  plan: TaskPlanStep[];
  steps: TaskPlanStep[];
  [key: string]: JsonValue | TaskPlanStep[] | undefined;
}

export interface CreateTaskRequest {
  text: string;
  deadline?: string;
  mode?: string;
  privacy?: string;
  session_id?: string;
}

export type AgentMode = "plan" | "build";
export type PermissionAction = "allow" | "ask" | "deny";

export interface PermissionRuleInput {
  tool: string;
  pattern: string;
  action: PermissionAction;
}

export interface RunRequest {
  task: string;
  session_id?: string;
  project_root?: string;
  task_id?: string;
  verify?: boolean;
  mode?: AgentMode;
  privacy?: string;
  permission_rules?: PermissionRuleInput[];
}

export interface ForcedLimitDemoResult extends AgentRunResponse {
  demo: {
    task: string;
    provider_a_failures: number;
    provider_a_calls: number;
    provider_b_calls: number;
    model_switches: string[];
    explanation: string;
    tests_passed: boolean;
  };
}

export interface AgentPlan {
  steps?: Array<{
    id?: string;
    title?: string;
    type?: string;
    risk?: string;
    estimated_tokens?: number;
    estimated_seconds?: number;
  }>;
  rationale?: string;
  source?: string;
  [key: string]: JsonValue | undefined;
}

export interface AgentStepRecord {
  index?: number;
  id?: string;
  title?: string;
  type?: string;
  risk?: string;
  summary?: string;
  success?: boolean;
  files_touched?: string[];
  diff?: string;
  approval_id?: string | null;
  router?: Record<string, JsonValue>;
  verification?: Record<string, JsonValue>;
  [key: string]: JsonValue | JsonValue[] | undefined;
}

export interface AgentEventRecord {
  id?: number;
  kind: string;
  agent: string;
  session_id: string;
  step_index: number;
  message: string;
  data: Record<string, JsonValue>;
  created_at?: string;
}

export interface AgentRunResponse {
  session_id: string;
  run_id?: string;
  task_id?: string;
  state: string;
  mode?: AgentMode | string;
  task?: string;
  project_root?: string;
  plan?: AgentPlan;
  summary?: string;
  blocked?: boolean;
  started_at?: string;
  elapsed_ms?: number;
  tokens_used?: number;
  steps?: AgentStepRecord[];
  checkpoints?: string[];
  events?: AgentEventRecord[];
  switches?: string[];
  verification?: Record<string, JsonValue>;
  approvals?: string[];
  pending_approval?: string | null;
  resumed?: boolean;
  user_id?: string;
  workspace_id?: string;
}

export type ApprovalState = "pending" | "approved" | "rejected" | string;

export interface ApprovalRecord {
  id: string;
  approval_id?: string;
  session_id: string;
  run_id: string;
  step_index: number;
  action: string;
  state: ApprovalState;
  risk: string;
  summary: string;
  diff: string;
  diff_sha256: string;
  files: string[];
  payload?: Record<string, JsonValue>;
  requested_at?: string;
  created_at?: string;
  at?: string;
  decided_at?: string | null;
  decided_by?: string | null;
  requested_by?: string | null;
  note?: string | null;
  reason?: string | null;
  organization_id?: string;
  workspace_id?: string;
  user_id?: string;
}

export interface ApprovalDecisionRequest {
  decision: "approve" | "reject";
  note?: string;
}

export interface ApprovalDecisionResponse extends ApprovalRecord {
  resume_required: boolean;
}

export interface ApprovalFileDecisionRequest {
  path: string;
  decision: "accept" | "reject";
  note?: string;
}

export interface WorkspaceRootInfo {
  workspace_root: string;
  exists: boolean;
}

export interface WorkspaceEntry {
  path: string;
  size: number;
  is_dir: boolean;
}

export interface WorkspaceTreeResponse {
  root: string;
  path: string;
  entries: WorkspaceEntry[];
}

export interface WorkspaceFile {
  path: string;
  size: number;
  binary: boolean;
  truncated: boolean;
  sha256: string;
  content: string;
}

export interface WorkspaceProjectInfo {
  valid: boolean;
  root: string;
  languages: string[];
  frameworks: string[];
  ignore_files: string[];
  profile: Record<string, JsonValue>;
  git: GitStatus;
}

export interface WorkspaceWriteRequest {
  root?: string | null;
  path: string;
  content: string;
  expected_sha256?: string | null;
}

export interface WorkspaceUploadRequest {
  root?: string | null;
  path: string;
  content_base64: string;
  overwrite?: boolean;
  expected_sha256?: string | null;
}

export interface WorkspaceDeleteRequest {
  root?: string | null;
  path: string;
  expected_sha256: string;
}

export interface WorkspaceWriteResponse {
  path: string;
  action: string;
  diff: string;
  before_sha256: string;
  after_sha256: string;
  before_exists: boolean;
  change_id: string;
}

export interface WorkspaceSearchRequest {
  root?: string | null;
  query: string;
  path?: string;
}

export interface WorkspaceSearchHit {
  path: string;
  line: number;
  text: string;
}

export interface WorkspaceChangeRecord {
  change_id: string;
  workspace_id: string;
  project_root: string;
  path: string;
  action: string;
  before_exists: boolean;
  before_sha256: string;
  after_sha256: string;
  diff: string;
  actor_id: string | null;
  created_at: string;
  rolled_back_at: string | null;
  rollback_change_id: string | null;
  session_id: string;
  task_id: string;
  run_id: string;
  agent_id: string;
  approval_id: string;
  origin: "editor" | "agent" | "rollback";
}

export interface WorkspaceChangesResponse {
  root: string;
  changes: WorkspaceChangeRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface WorkspaceRollbackRequest {
  root?: string | null;
  change_id: string;
  confirm?: boolean;
}

export interface WorkspaceRollbackPreviewRequest {
  root?: string | null;
  change_id: string;
}

export interface WorkspaceRollbackPreviewResponse {
  change_id: string;
  path: string;
  action: string;
  origin: string;
  session_id: string;
  task_id: string;
  approval_id: string;
  before_exists: boolean;
  before_sha256: string;
  expected_sha256: string;
  current_exists: boolean;
  current_sha256: string;
  can_rollback: boolean;
  reason: "unchanged" | "modified" | "missing" | "recreated" | "unavailable";
  diff: string;
  actor: string | null;
}

export interface WorkspaceRollbackResponse {
  rolled_back: boolean;
  change_id: string;
  rollback_change_id: string;
  path: string;
  diff: string;
  current: WorkspaceWriteResponse;
}

export interface MemoryScope {
  workspace_id: string;
  user_id: string;
  project_root: string;
  index_scope: string;
}

export interface ProjectMemoryEntry {
  entry_id: string;
  workspace_id: string;
  user_id: string;
  project_root: string;
  kind: string;
  content: string;
  source: string;
  trusted: boolean;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface MemoryStats {
  entries: number;
  trusted: number;
  untrusted: number;
  max_items: number;
}

export interface MemoryIndexStatus {
  enabled: boolean;
  use_embeddings: boolean;
  ignore_files: string[];
  exclude_globs: string[];
  files: number;
  chunks: number;
  embeddings: number;
  fts5: boolean;
  embedding_model: string;
  embedding_providers?: string[];
  embedding_models?: string[];
}

export interface MemoryEntriesResponse {
  scope: MemoryScope;
  entries: ProjectMemoryEntry[];
  retention: { max_items: number; max_content_chars: number };
  stats: MemoryStats;
  index: MemoryIndexStatus;
  policy: string;
}

export interface MemoryEntryCreateRequest {
  root?: string | null;
  content: string;
  kind?: string;
  source?: string;
  tags?: string[];
}

export interface MemoryEntryCreateResponse {
  entry: ProjectMemoryEntry;
  scope: MemoryScope;
  stats: MemoryStats;
}

export interface MemoryDeleteResponse {
  entry_id: string;
  deleted: boolean;
  scope: MemoryScope;
  stats: MemoryStats;
}

export interface MemoryClearRequest {
  root?: string | null;
  include_index?: boolean;
}

export interface MemoryClearResponse {
  deleted_entries: number;
  index_cleared: { files: number; chunks: number };
  scope: MemoryScope;
}

export interface MemorySession {
  session_id: string;
  workspace_id: string | null;
  files: Record<string, string>;
  updated_at: string;
}

export interface MemorySessionsResponse {
  workspace_id: string | null;
  sessions: MemorySession[];
}

export interface MemoryIndexResponse {
  scope: MemoryScope;
  index: MemoryIndexStatus;
}

export interface MemoryIndexBuildRequest {
  root?: string | null;
  force?: boolean;
  provider?: string | null;
  model?: string | null;
}

export interface ProviderEmbeddingBuildSummary {
  provider: string;
  model: string;
  chunks: number;
  stored: number;
  dimensions: number;
  batches: number;
}

export interface ProviderEmbeddingSearchSummary {
  provider: string;
  model: string;
  dimensions: number;
  usage: {
    prompt_tokens: number;
    total_tokens: number;
  };
}

export interface MemoryIndexBuildResponse {
  scope: MemoryScope;
  report: {
    files_indexed: number;
    files_skipped: number;
    chunks_indexed: number;
    skipped: Array<{ name: string; reason: string }>;
  };
  embeddings?: ProviderEmbeddingBuildSummary | null;
  index: MemoryIndexStatus;
}

export interface MemoryIndexSearchRequest {
  root?: string | null;
  query: string;
  top_k?: number;
  provider?: string | null;
  model?: string | null;
}

export interface MemorySearchHit {
  chunk_id: number;
  path: string;
  title: string;
  text: string;
  symbol_path: string;
  source: string;
  status: string;
  start_line: number;
  end_line: number;
  score: number;
}

export interface MemoryIndexSearchResponse {
  query: string;
  scope: MemoryScope;
  semantic?: ProviderEmbeddingSearchSummary | null;
  hits: MemorySearchHit[];
}

export type WorkflowStatus =
  | "planned"
  | "active"
  | "blocked"
  | "release_ready"
  | "completed";

export type WorkflowStage =
  | "research"
  | "planning"
  | "implementation"
  | "verification"
  | "review"
  | "release";

export type WorkflowGateState = "pending" | "approved" | "rejected";

export type WorkflowGateName = WorkflowStage | "merge";

export interface WorkflowRecord {
  workflow_id: string;
  workspace_id: string;
  title: string;
  goal: string;
  project_root: string;
  status: WorkflowStatus;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface WorkflowTaskRecord {
  task_id: string;
  workflow_id: string;
  workspace_id: string;
  title: string;
  stage: WorkflowStage;
  status: "todo" | "in_progress" | "blocked" | "done";
  priority: "low" | "medium" | "high";
  risk: "low" | "medium" | "high";
  estimate_minutes: number | null;
  created_at: string;
  updated_at: string;
}

export interface WorkflowCitationRecord {
  citation_id: string;
  workflow_id: string;
  workspace_id: string;
  claim: string;
  label: "fact" | "assumption";
  source_url: string | null;
  excerpt: string | null;
  created_by: string;
  created_at: string;
}

export interface WorkflowGateRecord {
  gate_id: string;
  workflow_id: string;
  workspace_id: string;
  name: WorkflowGateName;
  risk: "low" | "medium" | "high";
  summary: string;
  state: WorkflowGateState;
  requested_by: string;
  decided_by: string | null;
  note: string;
  created_at: string;
  decided_at: string | null;
}

export interface WorkflowSnapshot {
  workflow: WorkflowRecord;
  tasks: WorkflowTaskRecord[];
  citations: WorkflowCitationRecord[];
  gates: WorkflowGateRecord[];
}

export interface WorkflowsResponse {
  workspace_id: string;
  count: number;
  workflows: WorkflowRecord[];
}

export interface WorkflowCreateRequest {
  title: string;
  goal: string;
  root?: string | null;
}

export interface WorkflowStatusRequest {
  status: WorkflowStatus;
}

export interface WorkflowTaskCreateRequest {
  title: string;
  stage?: WorkflowStage;
  status?: WorkflowTaskRecord["status"];
  priority?: WorkflowTaskRecord["priority"];
  risk?: WorkflowTaskRecord["risk"];
  estimate_minutes?: number | null;
}

export interface WorkflowTaskUpdateRequest {
  title?: string;
  stage?: WorkflowStage;
  status?: WorkflowTaskRecord["status"];
  priority?: WorkflowTaskRecord["priority"];
  risk?: WorkflowTaskRecord["risk"];
  estimate_minutes?: number | null;
  clear_estimate?: boolean;
}

export interface WorkflowTaskResponse {
  task: WorkflowTaskRecord;
  snapshot: WorkflowSnapshot;
}

export interface WorkflowCitationCreateRequest {
  claim: string;
  label: "fact" | "assumption";
  source_url?: string | null;
  excerpt?: string | null;
}

export interface WorkflowCitationResponse {
  citation: WorkflowCitationRecord;
  snapshot: WorkflowSnapshot;
}

export interface WorkflowGateCreateRequest {
  name: WorkflowGateName;
  risk?: WorkflowGateRecord["risk"];
  summary: string;
}

export interface WorkflowGateDecisionRequest {
  decision: "approve" | "reject";
  note?: string;
}

export interface WorkflowGateResponse {
  gate: WorkflowGateRecord;
  snapshot: WorkflowSnapshot;
}

export interface WorkflowConfigCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface WorkflowReleaseReadiness {
  workflow_id: string;
  ready_for_release_planning: boolean;
  deployment_executed: false;
  mode: "planning_config_check_only";
  tasks: { total: number; done: number; unfinished: number; blocked: number };
  citations: { facts: number; assumptions: number; total: number };
  gates: { total: number; pending: number; rejected: number; approved: number };
  blockers: string[];
  config_checks: WorkflowConfigCheck[];
  note: string;
}

export type ProjectStatus = "active" | "archived";

export interface ProjectRecord {
  id: string;
  name: string;
  root_path: string;
  workspace_id: string;
  description: string;
  status: ProjectStatus | string;
  repo_url: string;
  default_branch: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectsResponse {
  workspace_id: string;
  count: number;
  projects: ProjectRecord[];
}

export interface ProjectResponse {
  project: ProjectRecord;
}

export interface ProjectCreateRequest {
  name: string;
  root?: string | null;
  description?: string;
}

export interface ProjectUpdateRequest {
  name?: string;
  description?: string;
  default_branch?: string;
}

export interface ProjectImportRequest {
  url: string;
  target: string;
  name?: string | null;
  branch?: string | null;
}

export interface ProjectImportResponse {
  project: ProjectRecord;
  import: Record<string, JsonValue>;
}

export interface ProjectDeleteResponse {
  project_id: string;
  deleted: boolean;
  files_preserved: boolean;
}

export interface ProjectOverview {
  project: ProjectRecord;
  profile: Record<string, JsonValue>;
  tasks: {
    count: number;
    items: TaskRecord[];
  };
  memory: {
    stats: MemoryStats;
    items: ProjectMemoryEntry[];
  };
  workflows: {
    count: number;
    items: WorkflowRecord[];
  };
  activity: AuditEvent[];
  files_preserved: boolean;
}

export interface TerminalRequest {
  root?: string | null;
  command: string;
}

export interface TerminalResult {
  root: string;
  check: string;
  command: string[];
  passed: boolean;
  failed: number;
  errors: string[];
  summary: string;
  raw_tail: string;
  exit_code: number | null;
  timed_out: boolean;
  unavailable: boolean;
  duration_ms: number;
}

export interface GitChange {
  path: string;
  status: string;
  index_status: string;
  worktree_status: string;
  staged: boolean;
  unstaged: boolean;
  untracked: boolean;
}

export interface GitStatus {
  repository: boolean;
  root: string;
  reason?: string;
  branch: string;
  detached: boolean;
  clean: boolean;
  changes: GitChange[];
}

export interface GitDiffResponse {
  path: string | null;
  staged: boolean;
  diff: string;
  truncated: boolean;
}

export interface GitBranchesResponse {
  current?: string;
  branches: string[];
  url?: string;
  truncated?: boolean;
}

export interface GitStageRequest {
  root?: string | null;
  paths: string[];
}

export interface GitCommitRequest {
  root?: string | null;
  message: string;
}

export interface GitCommitResponse {
  committed: boolean;
  message: string;
  output: string;
  truncated: boolean;
  status: GitStatus;
}

export interface GitCloneRequest {
  root?: string | null;
  url: string;
  target: string;
  branch?: string | null;
}

export interface GitCloneResponse {
  imported: boolean;
  root: string;
  url: string;
  branch: string;
  output: string;
  truncated: boolean;
  project: Record<string, JsonValue> | null;
}

export interface GitOperationRequest {
  root?: string | null;
  operation: string;
  remote?: string;
  branch?: string;
  approval_id?: string | null;
}

export interface GitOperationResponse {
  executed: boolean;
  approval_required: boolean;
  approval_id?: string;
  approval?: ApprovalRecord;
  summary?: string;
  result?: {
    operation: string;
    summary: string;
    output: string;
    truncated: boolean;
    status: GitStatus;
  };
}

export interface DecisionRecord {
  session_id: string;
  model: string;
  reason: string;
  [key: string]: JsonValue | undefined;
}

export interface CheckpointRecord {
  checkpoint_id: string;
  session_id: string;
  run_id: string;
  step_index: number;
  state: string;
  summary: string;
  created_at: string;
  [key: string]: JsonValue | undefined;
}

export interface CheckpointRewindRequest {
  checkpoint_id: string;
  confirm?: boolean;
}

export interface CheckpointRewindItem {
  change_id: string;
  rollback_change_id: string;
  path: string;
  diff: string;
}

export interface CheckpointRewindResponse {
  rewound: boolean;
  session_id: string;
  checkpoint_id: string;
  step_index: number;
  rolled_back: CheckpointRewindItem[];
}

export interface Usage {
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  cost_usd?: number;
}

export type RunEventType =
  | "token"
  | "routing"
  | "tool"
  | "approval"
  | "usage"
  | "error"
  | "done";

export interface RunEvent {
  event: RunEventType;
  run_id?: string;
  step?: number;
  data?: JsonValue;
  message?: string;
  state?: string;
}

export interface ApiErrorPayload {
  error: {
    message: string;
    type?: string;
    code?: string;
    param?: string | null;
  };
}

export interface HubPageParams {
  limit?: number;
  offset?: number;
}

export interface HubSourceRecord {
  source_id: string;
  source_type: string;
  title: string;
  url: string | null;
  license: string | null;
  fetched_at: string;
  verified_on: string | null;
  confidence: string;
  trust_level: string;
  notes: string | null;
}

export interface HubSourcesResponse {
  scope: "global_catalog";
  items: HubSourceRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface HubStaleItem {
  kind: string;
  subject: string;
  key: string;
  observed_at: string | null;
  valid_from: string | null;
  age_days: number;
  threshold_days: number;
  provenance: Record<string, JsonValue>;
}

export interface HubStaleResponse {
  scope: "global_catalog";
  as_of: string;
  thresholds: Record<string, number>;
  items: HubStaleItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface HubProvenanceItem {
  kind: string;
  subject: string;
  key: string;
  value: JsonValue;
  unit: string | null;
  valid_from: string | null;
  observed_at: string | null;
  quality: number;
  provenance: Record<string, JsonValue>;
}

export interface HubProvenanceResponse {
  scope: "global_catalog";
  model: string;
  items: HubProvenanceItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface HubRunRecord {
  run_id: string;
  started_at: string;
  finished_at: string | null;
  collector: string;
  status: string;
  items_seen: number;
  items_written: number;
  error: string | null;
}

export interface HubRunsResponse {
  scope: "global_catalog";
  items: HubRunRecord[];
  total: number;
  limit: number;
  offset: number;
}

export const API_PATHS = {
  authStatus: "/v1/ops/auth/status",
  signup: "/v1/ops/auth/signup",
  login: "/v1/ops/auth/login",
  logout: "/v1/ops/auth/logout",
  session: "/v1/ops/auth/session",
  verifyRequest: "/v1/ops/auth/verify/request",
  verifyConfirm: "/v1/ops/auth/verify/confirm",
  recover: "/v1/ops/auth/recover",
  reset: "/v1/ops/auth/reset",
  members: "/v1/ops/auth/members",
  audit: "/v1/ops/auth/audit",
  account: "/v1/ops/auth/account",
  accountExport: "/v1/ops/account/export",
  version: "/v1/ops/version",
  status: "/v1/ops/status",
  dashboard: "/v1/ops/studio/dashboard",
  settings: "/v1/ops/studio/settings",
  onboarding: "/v1/ops/studio/onboarding",
  providers: "/v1/ops/studio/providers",
  reports: "/v1/ops/studio/reports",
  routerCompare: "/v1/ops/studio/router/compare",
  routerLab: "/v1/ops/studio/router/lab",
  optimizerClassify: "/v1/ops/optimizer/classify",
  optimizerMatch: "/v1/ops/optimizer/match",
  optimizerScore: "/v1/ops/optimizer/score",
  optimizerRoute: "/v1/ops/optimizer/route",
  optimizerDecisions: "/v1/ops/optimizer/decisions",
  optimizerEvaluate: "/v1/ops/optimizer/evaluate",
  optimizerEvaluations: "/v1/ops/optimizer/evaluations",
  analytics: "/v1/ops/analytics",
  analyticsExportPreview: "/v1/ops/analytics/export-preview",
  apiProviders: "/api/v1/providers",
  apiModels: "/api/v1/models",
  decisions: "/v1/ops/decisions",
  tasks: "/v1/ops/tasks",
  plan: "/v1/ops/plan",
  forecast: "/v1/ops/forecast",
  gate: "/v1/ops/gate",
  consent: "/v1/ops/gate/consent",
  estimate: "/v1/ops/gate/estimate",
  agentRun: "/v1/ops/agents/run",
  demoRun: "/v1/ops/demo/run",
  approvals: "/v1/ops/approvals",
  research: "/v1/ops/research",
  hubSources: "/v1/ops/hub/sources",
  hubStale: "/v1/ops/hub/stale",
  hubProvenanceBase: "/v1/ops/hub/provenance",
  hubRuns: "/v1/ops/hub/runs",
  providerConfigBase: "/v1/ops/studio/providers",
  providerHealthBase: "/v1/ops/providers",
  checkpoints: "/v1/ops/checkpoints",
  events: "/v1/ops/events",
  workspaceRoot: "/v1/ops/workspace/root",
  workspaceProject: "/v1/ops/workspace/project",
  workspaceTree: "/v1/ops/workspace/tree",
  workspaceFile: "/v1/ops/workspace/file",
  workspaceFileDownload: "/v1/ops/workspace/file/download",
  workspaceFileUpload: "/v1/ops/workspace/file/upload",
  workspaceFileDelete: "/v1/ops/workspace/file/delete",
  workspaceSearch: "/v1/ops/workspace/search",
  workspaceChanges: "/v1/ops/workspace/changes",
  workspaceRollback: "/v1/ops/workspace/rollback",
  workspaceRollbackPreview: "/v1/ops/workspace/rollback/preview",
  workspaceTerminal: "/v1/ops/workspace/terminal",
  gitStatus: "/v1/ops/workspace/git/status",
  gitDiff: "/v1/ops/workspace/git/diff",
  gitBranches: "/v1/ops/workspace/git/branches",
  gitStage: "/v1/ops/workspace/git/stage",
  gitCommit: "/v1/ops/workspace/git/commit",
  gitClone: "/v1/ops/workspace/git/clone",
  gitOperation: "/v1/ops/workspace/git/operation",
  memoryEntries: "/v1/ops/memory/entries",
  memoryClear: "/v1/ops/memory/clear",
  memorySessions: "/v1/ops/memory/sessions",
  memoryIndex: "/v1/ops/memory/index",
  memoryIndexSearch: "/v1/ops/memory/index/search",
  workflows: "/v1/ops/workflows",
  projects: "/v1/ops/projects",
  projectsImport: "/v1/ops/projects/import",
} as const;

export interface RouteMeta {
  label: string;
  title: string;
  hash: string;
}

export const ROUTES: Record<AppRoute, RouteMeta> = {
  home: { label: "Home", title: "Home", hash: "/" },
  mission: { label: "Tasks", title: "Tasks", hash: "/tasks" },
  projects: { label: "Projects", title: "Projects", hash: "/projects" },
  workspace: { label: "Coding Workspace", title: "Coding Workspace", hash: "/workspace" },
  session: { label: "Sessions", title: "Sessions", hash: "/sessions" },
  agents: { label: "Agents", title: "Agents", hash: "/agents" },
  workflows: { label: "Workflows", title: "SDLC Workflows", hash: "/workflows" },
  router: { label: "Model Optimizer", title: "Model Optimizer", hash: "/optimizer" },
  models: { label: "Models", title: "Models", hash: "/models" },
  providers: { label: "Providers", title: "Providers", hash: "/providers" },
  benchmarks: { label: "Benchmarks", title: "Benchmarks", hash: "/benchmarks" },
  research: { label: "Research", title: "Research", hash: "/research" },
  quota: { label: "Usage & Quotas", title: "Usage & Quotas", hash: "/usage" },
  insights: { label: "Activity", title: "Activity", hash: "/activity" },
  memory: { label: "Memory", title: "Memory", hash: "/memory" },
  settings: { label: "Settings", title: "Settings", hash: "/settings" },
  security: { label: "Security", title: "Security", hash: "/security" },
  planner: { label: "Planner", title: "Planner", hash: "/planner" },
  extensions: { label: "Extensions", title: "Extensions", hash: "/extensions" },
  onboarding: { label: "Onboarding", title: "Onboarding", hash: "/onboarding" },
};
