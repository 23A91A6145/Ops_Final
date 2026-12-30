import {
  API_PATHS,
  type AccountExportResponse,
  type AgentEventRecord,
  type AgentRunResponse,
  type AnalyticsResponse,
  type ApiErrorPayload,
  type ApiPage,
  type ApprovalDecisionRequest,
  type ApprovalDecisionResponse,
  type ApprovalFileDecisionRequest,
  type ApprovalRecord,
  type AuditEvent,
  type AuthStatus,
  type CheckpointRecord,
  type CheckpointRewindRequest,
  type CheckpointRewindResponse,
  type CreateTaskRequest,
  type GitBranchesResponse,
  type GitCloneRequest,
  type GitCloneResponse,
  type GitCommitRequest,
  type GitCommitResponse,
  type GitDiffResponse,
  type GitOperationRequest,
  type GitOperationResponse,
  type GitStageRequest,
  type GitStatus,
  type TerminalRequest,
  type TerminalResult,
  type WorkspaceChangeRecord,
  type WorkspaceChangesResponse,
  type WorkspaceFile,
  type WorkspaceProjectInfo,
  type WorkspaceRollbackPreviewRequest,
  type WorkspaceRollbackPreviewResponse,
  type WorkspaceRollbackRequest,
  type WorkspaceRollbackResponse,
  type WorkspaceRootInfo,
  type WorkspaceSearchHit,
  type WorkspaceSearchRequest,
  type WorkspaceTreeResponse,
  type WorkspaceDeleteRequest,
  type WorkspaceUploadRequest,
  type WorkspaceWriteRequest,
  type WorkspaceWriteResponse,
  type Dashboard,
  type ForcedLimitDemoResult,
  type DecisionRecord,
  type ExportPreviewResponse,
  type Health,
  type InviteRequest,
  type LabComparison,
  type LoginRequest,
  type LoginResult,
  type MemoryClearRequest,
  type MemoryClearResponse,
  type MemoryDeleteResponse,
  type MemoryEntriesResponse,
  type MemoryEntryCreateRequest,
  type MemoryEntryCreateResponse,
  type MemoryIndexBuildRequest,
  type MemoryIndexBuildResponse,
  type MemoryIndexResponse,
  type MemoryIndexSearchRequest,
  type MemoryIndexSearchResponse,
  type MemorySessionsResponse,
  type MemberRoleRequest,
  type ModelSummary,
  type OptimizerClassification,
  type OptimizerEvaluationListParams,
  type OptimizerEvaluationListResponse,
  type OptimizerEvaluationRecord,
  type OptimizerEvaluationRequest,
  type OptimizerEvaluationResultsResponse,
  type OptimizerMatchResponse,
  type OptimizerRouteDecision,
  type OptimizerRouteRequest,
  type OptimizerScoreResponse,
  type OptimizerTaskRequest,
  type PlanRequest,
  type PlanResponse,
  type ProviderCheckResponse,
  type ProviderSummary,
  type ProjectCreateRequest,
  type ProjectDeleteResponse,
  type ProjectImportRequest,
  type ProjectImportResponse,
  type ProjectOverview,
  type ProjectResponse,
  type ProjectsResponse,
  type ProjectUpdateRequest,
  type ReportsResponse,
  type HubPageParams,
  type HubProvenanceResponse,
  type HubRunsResponse,
  type HubSourcesResponse,
  type HubStaleResponse,
  type ResearchRequest,
  type ResearchResponse,
  type WorkflowCitationCreateRequest,
  type WorkflowCitationResponse,
  type WorkflowCreateRequest,
  type WorkflowGateCreateRequest,
  type WorkflowGateDecisionRequest,
  type WorkflowGateResponse,
  type WorkflowReleaseReadiness,
  type WorkflowSnapshot,
  type WorkflowStatus,
  type WorkflowStatusRequest,
  type WorkflowTaskCreateRequest,
  type WorkflowTaskResponse,
  type WorkflowTaskUpdateRequest,
  type WorkflowsResponse,
  type RunEvent,
  type RunEventType,
  type RunRequest,
  type RouterCompareRequest,
  type RouterLabResponse,
  type SessionInfo,
  type StudioSettings,
  type TaskRecord,
  type TokenDelivery,
  type User,
  type VersionInfo,
  type WorkspaceMember,
} from "@ops/contracts";

export class OpsApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly payload: ApiErrorPayload | null;

  constructor(message: string, status: number, code = "request_failed", payload: ApiErrorPayload | null = null) {
    super(message);
    this.name = "OpsApiError";
    this.status = status;
    this.code = code;
    this.payload = payload;
  }
}

export interface OpsClientOptions {
  baseUrl?: string;
  fetch?: typeof fetch;
  credentials?: RequestCredentials;
}

type RequestOptions = Omit<RequestInit, "body"> & { body?: unknown };

function parseError(payload: unknown, status: number): OpsApiError {
  const typed = payload as Partial<ApiErrorPayload> | null;
  const message = typed?.error?.message ?? `request failed with status ${status}`;
  return new OpsApiError(message, status, typed?.error?.code ?? "request_failed", typed as ApiErrorPayload);
}

export class OpsClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly credentials: RequestCredentials;
  private csrf: string | null = null;

  constructor(options: OpsClientOptions = {}) {
    this.baseUrl = options.baseUrl ?? "";
    this.fetchImpl = options.fetch ?? globalThis.fetch.bind(globalThis);
    this.credentials = options.credentials ?? "same-origin";
  }

  setCsrf(token: string | null): void {
    this.csrf = token;
  }

  getCsrf(): string | null {
    return this.csrf;
  }

  private async request<T>(path: string, init: RequestOptions = {}): Promise<T> {
    const method = (init.method ?? "GET").toUpperCase();
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (init.body !== undefined && !(init.body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
    }
    if (!["GET", "HEAD", "OPTIONS"].includes(method) && this.csrf) {
      headers.set("x-ops-csrf", this.csrf);
    }
    const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
      ...init,
      method,
      headers,
      credentials: this.credentials,
      body:
        init.body === undefined
          ? undefined
          : init.body instanceof FormData
            ? init.body
            : JSON.stringify(init.body),
    });
    const text = await response.text();
    const payload = text ? (JSON.parse(text) as unknown) : null;
    if (!response.ok) {
      throw parseError(payload, response.status);
    }
    return payload as T;
  }

  async authStatus(): Promise<AuthStatus> {
    return this.request<AuthStatus>(API_PATHS.authStatus);
  }

  async session(): Promise<SessionInfo> {
    const info = await this.request<SessionInfo>(API_PATHS.session);
    this.csrf = info.csrf;
    return info;
  }

  async login(credentials: LoginRequest): Promise<LoginResult> {
    const result = await this.request<LoginResult>(API_PATHS.login, {
      method: "POST",
      body: credentials,
    });
    this.csrf = result.csrf;
    return result;
  }

  async signup(credentials: LoginRequest): Promise<LoginResult> {
    const result = await this.request<LoginResult>(API_PATHS.signup, {
      method: "POST",
      body: credentials,
    });
    this.csrf = result.csrf;
    return result;
  }

  async logout(): Promise<{ signed_out: boolean }> {
    const result = await this.request<{ signed_out: boolean }>(API_PATHS.logout, {
      method: "POST",
    });
    this.csrf = null;
    return result;
  }

  async requestEmailVerification(): Promise<TokenDelivery> {
    return this.request<TokenDelivery>(API_PATHS.verifyRequest, { method: "POST" });
  }

  async confirmEmailVerification(token: string): Promise<{ verified: boolean; user: User }> {
    return this.request<{ verified: boolean; user: User }>(API_PATHS.verifyConfirm, {
      method: "POST",
      body: { token },
    });
  }

  async requestPasswordReset(email: string): Promise<TokenDelivery> {
    return this.request<TokenDelivery>(API_PATHS.recover, {
      method: "POST",
      body: { email },
    });
  }

  async resetPassword(token: string, password: string): Promise<{ reset: boolean; user: User }> {
    return this.request<{ reset: boolean; user: User }>(API_PATHS.reset, {
      method: "POST",
      body: { token, password },
    });
  }

  async members(): Promise<{ workspace_id: string; members: WorkspaceMember[] }> {
    return this.request<{ workspace_id: string; members: WorkspaceMember[] }>(API_PATHS.members);
  }

  async inviteMember(payload: InviteRequest): Promise<{ member: WorkspaceMember }> {
    return this.request<{ member: WorkspaceMember }>(API_PATHS.members, {
      method: "POST",
      body: payload,
    });
  }

  async updateMemberRole(
    userId: string,
    payload: MemberRoleRequest,
  ): Promise<{ member: WorkspaceMember }> {
    return this.request<{ member: WorkspaceMember }>(
      `${API_PATHS.members}/${encodeURIComponent(userId)}/role`,
      { method: "PUT", body: payload },
    );
  }

  async audit(limit = 50): Promise<{ workspace_id: string; events: AuditEvent[] }> {
    return this.request<{ workspace_id: string; events: AuditEvent[] }>(
      `${API_PATHS.audit}?limit=${limit}`,
    );
  }

  async deleteAccount(password: string): Promise<{ deleted: boolean }> {
    const result = await this.request<{ deleted: boolean }>(API_PATHS.account, {
      method: "DELETE",
      body: { password },
    });
    this.csrf = null;
    return result;
  }

  async version(): Promise<VersionInfo> {
    return this.request<VersionInfo>(API_PATHS.version);
  }

  async health(): Promise<Health> {
    return this.request<Health>(API_PATHS.status);
  }

  async dashboard(): Promise<Dashboard> {
    return this.request<Dashboard>(API_PATHS.dashboard);
  }

  async settings(): Promise<StudioSettings> {
    return this.request<StudioSettings>(API_PATHS.settings);
  }

  async updateSettings(patch: Record<string, unknown>): Promise<StudioSettings> {
    return this.request<StudioSettings>(API_PATHS.settings, { method: "PUT", body: patch });
  }

  async providers(): Promise<ApiPage<ProviderSummary>> {
    return this.request<ApiPage<ProviderSummary>>(API_PATHS.apiProviders);
  }

  async testProvider(name: string): Promise<ProviderCheckResponse> {
    return this.request<ProviderCheckResponse>(
      `${API_PATHS.providerConfigBase}/${encodeURIComponent(name)}/test`,
      { method: "POST", body: {} },
    );
  }

  async probeProvider(name: string): Promise<ProviderCheckResponse> {
    return this.request<ProviderCheckResponse>(
      `${API_PATHS.providerConfigBase}/${encodeURIComponent(name)}/probe`,
      { method: "POST", body: {} },
    );
  }

  async providerHealth(
    name: string,
    live = false,
  ): Promise<ProviderCheckResponse> {
    const query = new URLSearchParams({ live: String(live) });
    return this.request<ProviderCheckResponse>(
      `${API_PATHS.providerHealthBase}/${encodeURIComponent(name)}/health?${query}`,
      { method: "GET" },
    );
  }

  async setModelPreference(
    provider: string,
    model: string,
    payload: { enabled?: boolean; preferred?: boolean; manual?: boolean },
  ): Promise<{ provider: string; model: string; enabled: boolean; preferred: boolean; manual: boolean; updated_at: string }> {
    const query = new URLSearchParams();
    if (payload.enabled !== undefined) query.set("enabled", String(payload.enabled));
    if (payload.preferred !== undefined) query.set("preferred", String(payload.preferred));
    if (payload.manual !== undefined) query.set("manual", String(payload.manual));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<{ provider: string; model: string; enabled: boolean; preferred: boolean; manual: boolean; updated_at: string }>(
      `${API_PATHS.providerHealthBase}/${encodeURIComponent(provider)}/models/${encodeURIComponent(model)}/preference${suffix}`,
      { method: "POST" },
    );
  }

  async research(payload: ResearchRequest): Promise<ResearchResponse> {
    return this.request<ResearchResponse>(API_PATHS.research, {
      method: "POST",
      body: payload,
    });
  }

  private hubQuery(params?: HubPageParams): string {
    const query = new URLSearchParams();
    if (params?.limit !== undefined) {
      query.set("limit", String(params.limit));
    }
    if (params?.offset !== undefined) {
      query.set("offset", String(params.offset));
    }
    const qs = query.toString();
    return qs ? `?${qs}` : "";
  }

  async hubSources(params?: HubPageParams): Promise<HubSourcesResponse> {
    return this.request<HubSourcesResponse>(`${API_PATHS.hubSources}${this.hubQuery(params)}`);
  }

  async hubStale(params?: HubPageParams): Promise<HubStaleResponse> {
    return this.request<HubStaleResponse>(`${API_PATHS.hubStale}${this.hubQuery(params)}`);
  }

  async hubProvenance(model: string, params?: HubPageParams): Promise<HubProvenanceResponse> {
    const encoded = model
      .split("/")
      .map((part) => encodeURIComponent(part))
      .join("/");
    return this.request<HubProvenanceResponse>(
      `${API_PATHS.hubProvenanceBase}/${encoded}${this.hubQuery(params)}`,
    );
  }

  async hubRuns(params?: HubPageParams): Promise<HubRunsResponse> {
    return this.request<HubRunsResponse>(`${API_PATHS.hubRuns}${this.hubQuery(params)}`);
  }

  async models(
    params: { provider?: string; q?: string; limit?: number } = {},
  ): Promise<ApiPage<ModelSummary>> {
    const query = new URLSearchParams();
    if (params.provider) {
      query.set("provider", params.provider);
    }
    if (params.q) {
      query.set("q", params.q);
    }
    if (params.limit) {
      query.set("limit", String(params.limit));
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<ApiPage<ModelSummary>>(`${API_PATHS.apiModels}${suffix}`);
  }

  async plan(payload: PlanRequest): Promise<PlanResponse> {
    return this.request<PlanResponse>(API_PATHS.plan, { method: "POST", body: payload });
  }

  async analytics(days = 7): Promise<AnalyticsResponse> {
    return this.request<AnalyticsResponse>(`${API_PATHS.analytics}?days=${days}`);
  }

  async reports(days = 7): Promise<ReportsResponse> {
    return this.request<ReportsResponse>(`${API_PATHS.reports}?days=${days}`);
  }

  async exportAccount(): Promise<AccountExportResponse> {
    return this.request<AccountExportResponse>(API_PATHS.accountExport);
  }

  async exportPreview(days = 7): Promise<ExportPreviewResponse> {
    return this.request<ExportPreviewResponse>(
      `${API_PATHS.analyticsExportPreview}?days=${days}`,
      {
        method: "POST",
        body: {},
      },
    );
  }

  async compareModels(payload: RouterCompareRequest): Promise<LabComparison> {
    return this.request<LabComparison>(API_PATHS.routerCompare, {
      method: "POST",
      body: payload,
    });
  }

  async routerLab(limit = 10): Promise<RouterLabResponse> {
    return this.request<RouterLabResponse>(`${API_PATHS.routerLab}?limit=${limit}`);
  }

  async optimizerClassify(payload: OptimizerTaskRequest): Promise<OptimizerClassification> {
    return this.request<OptimizerClassification>(API_PATHS.optimizerClassify, {
      method: "POST",
      body: payload,
    });
  }

  async optimizerMatch(
    payload: OptimizerTaskRequest & { model_ids?: string[] },
  ): Promise<OptimizerMatchResponse> {
    return this.request<OptimizerMatchResponse>(API_PATHS.optimizerMatch, {
      method: "POST",
      body: payload,
    });
  }

  async optimizerScore(
    payload: OptimizerTaskRequest & { model_ids?: string[] },
  ): Promise<OptimizerScoreResponse> {
    return this.request<OptimizerScoreResponse>(API_PATHS.optimizerScore, {
      method: "POST",
      body: payload,
    });
  }

  async optimizerRoute(payload: OptimizerRouteRequest): Promise<OptimizerRouteDecision> {
    return this.request<OptimizerRouteDecision>(API_PATHS.optimizerRoute, {
      method: "POST",
      body: payload,
    });
  }

  async optimizerDecisions(limit = 50): Promise<{ decisions: DecisionRecord[] }> {
    return this.request<{ decisions: DecisionRecord[] }>(
      `${API_PATHS.optimizerDecisions}?limit=${limit}`,
    );
  }

  async optimizerEvaluate(
    payload: OptimizerEvaluationRequest = {},
  ): Promise<OptimizerEvaluationRecord> {
    return this.request<OptimizerEvaluationRecord>(API_PATHS.optimizerEvaluate, {
      method: "POST",
      body: payload,
    });
  }

  async optimizerEvaluations(
    params: OptimizerEvaluationListParams = {},
  ): Promise<OptimizerEvaluationListResponse> {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        query.set(key, String(value));
      }
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<OptimizerEvaluationListResponse>(
      `${API_PATHS.optimizerEvaluations}${suffix}`,
    );
  }

  async optimizerEvaluation(evalId: string): Promise<OptimizerEvaluationRecord> {
    return this.request<OptimizerEvaluationRecord>(
      `${API_PATHS.optimizerEvaluations}/${encodeURIComponent(evalId)}`,
    );
  }

  async optimizerEvaluationResults(
    evalId: string,
    params: { limit?: number; offset?: number } = {},
  ): Promise<OptimizerEvaluationResultsResponse> {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) {
        query.set(key, String(value));
      }
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<OptimizerEvaluationResultsResponse>(
      `${API_PATHS.optimizerEvaluations}/${encodeURIComponent(evalId)}/results${suffix}`,
    );
  }

  async decisions(): Promise<{ decisions: DecisionRecord[] }> {
    return this.request<{ decisions: DecisionRecord[] }>(API_PATHS.decisions);
  }

  async listTasks(): Promise<{ tasks: TaskRecord[] }> {
    return this.request<{ tasks: TaskRecord[] }>(API_PATHS.tasks);
  }

  async getTask(taskId: string): Promise<TaskRecord> {
    return this.request<TaskRecord>(`${API_PATHS.tasks}/${encodeURIComponent(taskId)}`);
  }

  async createTask(payload: CreateTaskRequest): Promise<TaskRecord> {
    return this.request<TaskRecord>(API_PATHS.tasks, { method: "POST", body: payload });
  }

  async runAgent(payload: RunRequest): Promise<AgentRunResponse> {
    return this.request<AgentRunResponse>(API_PATHS.agentRun, {
      method: "POST",
      body: payload,
    });
  }

  async runDemo(payload: { project_root?: string; session_id?: string } = {}): Promise<ForcedLimitDemoResult> {
    return this.request<ForcedLimitDemoResult>(API_PATHS.demoRun, {
      method: "POST",
      body: payload,
    });
  }

  async cancelRun(sessionId: string): Promise<{ session_id?: string; cancelled: boolean }> {
    return this.request<{ session_id?: string; cancelled: boolean }>(
      `/v1/ops/agents/${encodeURIComponent(sessionId)}/cancel`,
      { method: "POST" },
    );
  }

  async resumeRun(sessionId: string): Promise<AgentRunResponse> {
    return this.request<AgentRunResponse>(
      `/v1/ops/agents/${encodeURIComponent(sessionId)}/resume`,
      { method: "POST" },
    );
  }

  async checkpoints(
    sessionId: string,
  ): Promise<{ session_id?: string; checkpoints: CheckpointRecord[] }> {
    return this.request<{ session_id?: string; checkpoints: CheckpointRecord[] }>(
      `${API_PATHS.checkpoints}/${encodeURIComponent(sessionId)}`,
    );
  }

  async agentEvents(
    sessionId: string,
  ): Promise<{ session_id: string; events: AgentEventRecord[] }> {
    return this.request<{ session_id: string; events: AgentEventRecord[] }>(
      `/v1/ops/agents/${encodeURIComponent(sessionId)}/events`,
    );
  }

  async approvals(params: { session_id?: string; state?: string } = {}): Promise<{
    approvals: ApprovalRecord[];
  }> {
    const query = new URLSearchParams();
    if (params.session_id) {
      query.set("session_id", params.session_id);
    }
    if (params.state) {
      query.set("state", params.state);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<{ approvals: ApprovalRecord[] }>(`${API_PATHS.approvals}${suffix}`);
  }

  async approval(approvalId: string): Promise<ApprovalRecord> {
    return this.request<ApprovalRecord>(
      `${API_PATHS.approvals}/${encodeURIComponent(approvalId)}`,
    );
  }

  async decideApproval(
    approvalId: string,
    payload: ApprovalDecisionRequest,
  ): Promise<ApprovalDecisionResponse> {
    return this.request<ApprovalDecisionResponse>(
      `${API_PATHS.approvals}/${encodeURIComponent(approvalId)}/decision`,
      { method: "POST", body: payload },
    );
  }

  async decideApprovalFile(
    approvalId: string,
    payload: ApprovalFileDecisionRequest,
  ): Promise<ApprovalRecord> {
    return this.request<ApprovalRecord>(
      `${API_PATHS.approvals}/${encodeURIComponent(approvalId)}/files`,
      { method: "POST", body: payload },
    );
  }

  async rewindCheckpoint(
    sessionId: string,
    payload: CheckpointRewindRequest,
  ): Promise<CheckpointRewindResponse> {
    return this.request<CheckpointRewindResponse>(
      `${API_PATHS.checkpoints}/${encodeURIComponent(sessionId)}/rewind`,
      { method: "POST", body: payload },
    );
  }

  async workspaceRoot(): Promise<WorkspaceRootInfo> {
    return this.request<WorkspaceRootInfo>(API_PATHS.workspaceRoot);
  }

  async workspaceProject(root?: string): Promise<WorkspaceProjectInfo> {
    const query = new URLSearchParams();
    if (root) {
      query.set("root", root);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<WorkspaceProjectInfo>(`${API_PATHS.workspaceProject}${suffix}`);
  }

  async workspaceTree(
    params: { root?: string; path?: string; depth?: number } = {},
  ): Promise<WorkspaceTreeResponse> {
    const query = new URLSearchParams();
    if (params.root) {
      query.set("root", params.root);
    }
    query.set("path", params.path ?? ".");
    query.set("depth", String(params.depth ?? 3));
    return this.request<WorkspaceTreeResponse>(`${API_PATHS.workspaceTree}?${query.toString()}`);
  }

  async workspaceFile(path: string, root?: string): Promise<WorkspaceFile> {
    const query = new URLSearchParams({ path });
    if (root) {
      query.set("root", root);
    }
    return this.request<WorkspaceFile>(`${API_PATHS.workspaceFile}?${query.toString()}`);
  }

  async saveWorkspaceFile(payload: WorkspaceWriteRequest): Promise<WorkspaceWriteResponse> {
    return this.request<WorkspaceWriteResponse>(API_PATHS.workspaceFile, {
      method: "PUT",
      body: payload,
    });
  }

  async uploadWorkspaceFile(payload: WorkspaceUploadRequest): Promise<WorkspaceWriteResponse> {
    return this.request<WorkspaceWriteResponse>(API_PATHS.workspaceFileUpload, {
      method: "POST",
      body: payload,
    });
  }

  async deleteWorkspaceFile(payload: WorkspaceDeleteRequest): Promise<WorkspaceWriteResponse> {
    return this.request<WorkspaceWriteResponse>(API_PATHS.workspaceFileDelete, {
      method: "POST",
      body: payload,
    });
  }

  async downloadWorkspaceFile(path: string, root?: string): Promise<Blob> {
    const query = new URLSearchParams({ path });
    if (root) {
      query.set("root", root);
    }
    const response = await this.fetchImpl(
      `${this.baseUrl}${API_PATHS.workspaceFileDownload}?${query.toString()}`,
      {
        method: "GET",
        headers: { Accept: "*/*" },
        credentials: this.credentials,
      },
    );
    if (!response.ok) {
      const text = await response.text();
      let payload: unknown = null;
      if (text) {
        try {
          payload = JSON.parse(text) as unknown;
        } catch {
          payload = null;
        }
      }
      throw parseError(payload, response.status);
    }
    return response.blob();
  }

  async searchWorkspace(payload: WorkspaceSearchRequest): Promise<{
    query: string;
    hits: WorkspaceSearchHit[];
  }> {
    return this.request<{ query: string; hits: WorkspaceSearchHit[] }>(
      API_PATHS.workspaceSearch,
      { method: "POST", body: payload },
    );
  }

  async workspaceChanges(
    params: {
      root?: string;
      limit?: number;
      offset?: number;
      session_id?: string;
      task_id?: string;
      path?: string;
      origin?: string;
    } = {},
  ): Promise<WorkspaceChangesResponse> {
    const query = new URLSearchParams();
    for (const key of [
      "root",
      "limit",
      "offset",
      "session_id",
      "task_id",
      "path",
      "origin",
    ] as const) {
      const value = params[key];
      if (value !== undefined && value !== "") {
        query.set(key, String(value));
      }
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<WorkspaceChangesResponse>(
      `${API_PATHS.workspaceChanges}${suffix}`,
    );
  }

  async workspaceChange(changeId: string): Promise<WorkspaceChangeRecord> {
    const records = await this.workspaceChanges({ limit: 200 });
    const record = records.changes.find((item) => item.change_id === changeId);
    if (!record) {
      throw new OpsApiError("workspace change not found", 404, "not_found");
    }
    return record;
  }

  async previewWorkspaceRollback(
    payload: WorkspaceRollbackPreviewRequest,
  ): Promise<WorkspaceRollbackPreviewResponse> {
    return this.request<WorkspaceRollbackPreviewResponse>(API_PATHS.workspaceRollbackPreview, {
      method: "POST",
      body: payload,
    });
  }

  async rollbackWorkspace(payload: WorkspaceRollbackRequest): Promise<WorkspaceRollbackResponse> {
    return this.request<WorkspaceRollbackResponse>(API_PATHS.workspaceRollback, {
      method: "POST",
      body: { confirm: true, ...payload },
    });
  }

  async runTerminal(payload: TerminalRequest): Promise<TerminalResult> {
    return this.request<TerminalResult>(API_PATHS.workspaceTerminal, {
      method: "POST",
      body: payload,
    });
  }

  async gitStatus(root?: string): Promise<GitStatus> {
    const query = new URLSearchParams();
    if (root) {
      query.set("root", root);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<GitStatus>(`${API_PATHS.gitStatus}${suffix}`);
  }

  async gitDiff(
    params: { root?: string; path?: string; staged?: boolean } = {},
  ): Promise<GitDiffResponse> {
    const query = new URLSearchParams();
    if (params.root) {
      query.set("root", params.root);
    }
    if (params.path) {
      query.set("path", params.path);
    }
    if (params.staged) {
      query.set("staged", "true");
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<GitDiffResponse>(`${API_PATHS.gitDiff}${suffix}`);
  }

  async gitBranches(params: { root?: string; url?: string } = {}): Promise<GitBranchesResponse> {
    const query = new URLSearchParams();
    if (params.root) {
      query.set("root", params.root);
    }
    if (params.url) {
      query.set("url", params.url);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<GitBranchesResponse>(`${API_PATHS.gitBranches}${suffix}`);
  }

  async gitStage(payload: GitStageRequest): Promise<GitStatus> {
    return this.request<GitStatus>(API_PATHS.gitStage, { method: "POST", body: payload });
  }

  async gitCommit(payload: GitCommitRequest): Promise<GitCommitResponse> {
    return this.request<GitCommitResponse>(API_PATHS.gitCommit, {
      method: "POST",
      body: payload,
    });
  }

  async gitClone(payload: GitCloneRequest): Promise<GitCloneResponse> {
    return this.request<GitCloneResponse>(API_PATHS.gitClone, {
      method: "POST",
      body: payload,
    });
  }

  async gitOperation(payload: GitOperationRequest): Promise<GitOperationResponse> {
    return this.request<GitOperationResponse>(API_PATHS.gitOperation, {
      method: "POST",
      body: payload,
    });
  }

  async memoryEntries(root?: string): Promise<MemoryEntriesResponse> {
    const query = new URLSearchParams();
    if (root) {
      query.set("root", root);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<MemoryEntriesResponse>(`${API_PATHS.memoryEntries}${suffix}`);
  }

  async createMemoryEntry(payload: MemoryEntryCreateRequest): Promise<MemoryEntryCreateResponse> {
    return this.request<MemoryEntryCreateResponse>(API_PATHS.memoryEntries, {
      method: "POST",
      body: payload,
    });
  }

  async deleteMemoryEntry(entryId: string, root?: string): Promise<MemoryDeleteResponse> {
    const query = new URLSearchParams();
    if (root) {
      query.set("root", root);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<MemoryDeleteResponse>(
      `${API_PATHS.memoryEntries}/${encodeURIComponent(entryId)}${suffix}`,
      { method: "DELETE" },
    );
  }

  async clearMemory(payload: MemoryClearRequest = {}): Promise<MemoryClearResponse> {
    return this.request<MemoryClearResponse>(API_PATHS.memoryClear, {
      method: "POST",
      body: payload,
    });
  }

  async memorySessions(): Promise<MemorySessionsResponse> {
    return this.request<MemorySessionsResponse>(API_PATHS.memorySessions);
  }

  async deleteMemorySession(sessionId: string): Promise<{ session_id: string; deleted: boolean }> {
    return this.request<{ session_id: string; deleted: boolean }>(
      `${API_PATHS.memorySessions}/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
    );
  }

  async memoryIndex(root?: string): Promise<MemoryIndexResponse> {
    const query = new URLSearchParams();
    if (root) {
      query.set("root", root);
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<MemoryIndexResponse>(`${API_PATHS.memoryIndex}${suffix}`);
  }

  async buildMemoryIndex(payload: MemoryIndexBuildRequest = {}): Promise<MemoryIndexBuildResponse> {
    return this.request<MemoryIndexBuildResponse>(API_PATHS.memoryIndex, {
      method: "POST",
      body: payload,
    });
  }

  async searchMemoryIndex(payload: MemoryIndexSearchRequest): Promise<MemoryIndexSearchResponse> {
    return this.request<MemoryIndexSearchResponse>(API_PATHS.memoryIndexSearch, {
      method: "POST",
      body: payload,
    });
  }

  async projects(
    params: { include_archived?: boolean; limit?: number } = {},
  ): Promise<ProjectsResponse> {
    const query = new URLSearchParams();
    if (params.include_archived) {
      query.set("include_archived", "true");
    }
    if (typeof params.limit === "number") {
      query.set("limit", String(params.limit));
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<ProjectsResponse>(`${API_PATHS.projects}${suffix}`);
  }

  async project(projectId: string): Promise<ProjectResponse> {
    return this.request<ProjectResponse>(
      `${API_PATHS.projects}/${encodeURIComponent(projectId)}`,
    );
  }

  async createProject(payload: ProjectCreateRequest): Promise<ProjectResponse> {
    return this.request<ProjectResponse>(API_PATHS.projects, {
      method: "POST",
      body: payload,
    });
  }

  async importProject(payload: ProjectImportRequest): Promise<ProjectImportResponse> {
    return this.request<ProjectImportResponse>(API_PATHS.projectsImport, {
      method: "POST",
      body: payload,
    });
  }

  async projectOverview(projectId: string): Promise<ProjectOverview> {
    return this.request<ProjectOverview>(
      `${API_PATHS.projects}/${encodeURIComponent(projectId)}/overview`,
    );
  }

  async updateProject(
    projectId: string,
    payload: ProjectUpdateRequest,
  ): Promise<ProjectResponse> {
    return this.request<ProjectResponse>(
      `${API_PATHS.projects}/${encodeURIComponent(projectId)}`,
      { method: "PATCH", body: payload },
    );
  }

  async archiveProject(projectId: string): Promise<ProjectResponse> {
    return this.request<ProjectResponse>(
      `${API_PATHS.projects}/${encodeURIComponent(projectId)}/archive`,
      { method: "POST" },
    );
  }

  async restoreProject(projectId: string): Promise<ProjectResponse> {
    return this.request<ProjectResponse>(
      `${API_PATHS.projects}/${encodeURIComponent(projectId)}/restore`,
      { method: "POST" },
    );
  }

  async deleteProject(projectId: string): Promise<ProjectDeleteResponse> {
    return this.request<ProjectDeleteResponse>(
      `${API_PATHS.projects}/${encodeURIComponent(projectId)}`,
      { method: "DELETE" },
    );
  }

  async workflows(params: { status?: WorkflowStatus; limit?: number } = {}): Promise<WorkflowsResponse> {
    const query = new URLSearchParams();
    if (params.status) {
      query.set("status", params.status);
    }
    if (typeof params.limit === "number") {
      query.set("limit", String(params.limit));
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<WorkflowsResponse>(`${API_PATHS.workflows}${suffix}`);
  }

  async createWorkflow(payload: WorkflowCreateRequest): Promise<WorkflowSnapshot> {
    return this.request<WorkflowSnapshot>(API_PATHS.workflows, {
      method: "POST",
      body: payload,
    });
  }

  async workflow(workflowId: string): Promise<WorkflowSnapshot> {
    return this.request<WorkflowSnapshot>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}`,
    );
  }

  async setWorkflowStatus(
    workflowId: string,
    payload: WorkflowStatusRequest,
  ): Promise<WorkflowSnapshot> {
    return this.request<WorkflowSnapshot>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/status`,
      { method: "POST", body: payload },
    );
  }

  async deleteWorkflow(
    workflowId: string,
  ): Promise<{ workflow_id: string; deleted: boolean }> {
    return this.request<{ workflow_id: string; deleted: boolean }>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}`,
      { method: "DELETE" },
    );
  }

  async addWorkflowTask(
    workflowId: string,
    payload: WorkflowTaskCreateRequest,
  ): Promise<WorkflowTaskResponse> {
    return this.request<WorkflowTaskResponse>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/tasks`,
      { method: "POST", body: payload },
    );
  }

  async updateWorkflowTask(
    workflowId: string,
    taskId: string,
    payload: WorkflowTaskUpdateRequest,
  ): Promise<WorkflowTaskResponse> {
    return this.request<WorkflowTaskResponse>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/tasks/${encodeURIComponent(taskId)}`,
      { method: "PATCH", body: payload },
    );
  }

  async addWorkflowCitation(
    workflowId: string,
    payload: WorkflowCitationCreateRequest,
  ): Promise<WorkflowCitationResponse> {
    return this.request<WorkflowCitationResponse>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/citations`,
      { method: "POST", body: payload },
    );
  }

  async addWorkflowGate(
    workflowId: string,
    payload: WorkflowGateCreateRequest,
  ): Promise<WorkflowGateResponse> {
    return this.request<WorkflowGateResponse>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/gates`,
      { method: "POST", body: payload },
    );
  }

  async decideWorkflowGate(
    workflowId: string,
    gateId: string,
    payload: WorkflowGateDecisionRequest,
  ): Promise<WorkflowGateResponse> {
    return this.request<WorkflowGateResponse>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/gates/${encodeURIComponent(gateId)}/decision`,
      { method: "POST", body: payload },
    );
  }

  async workflowReleaseReadiness(workflowId: string): Promise<WorkflowReleaseReadiness> {
    return this.request<WorkflowReleaseReadiness>(
      `${API_PATHS.workflows}/${encodeURIComponent(workflowId)}/release-readiness`,
    );
  }

  openEvents(
    handlers: Partial<Record<RunEventType, (event: RunEvent) => void>>,
    path = API_PATHS.events,
  ): () => void {
    const source = new EventSource(`${this.baseUrl}${path}`, { withCredentials: true });
    const eventTypes: RunEventType[] = [
      "token",
      "routing",
      "tool",
      "approval",
      "usage",
      "error",
      "done",
    ];
    for (const type of eventTypes) {
      const handler = handlers[type];
      if (!handler) {
        continue;
      }
      source.addEventListener(type, (raw) => {
        const message = raw as MessageEvent<string>;
        try {
          handler(JSON.parse(message.data) as RunEvent);
        } catch {
          handler({ event: type, message: message.data });
        }
      });
    }
    source.onerror = () => {
      handlers.error?.({ event: "error", message: "event stream disconnected" });
    };
    return () => source.close();
  }
}

export function createOpsClient(options: OpsClientOptions = {}): OpsClient {
  return new OpsClient(options);
}
