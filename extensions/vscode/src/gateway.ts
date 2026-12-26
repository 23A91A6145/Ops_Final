export const SESSION_KEY = "ops.session";
export const CSRF_KEY = "ops.csrf";
export const EMAIL_KEY = "ops.email";

export interface SecretStore {
  get(key: string): Thenable<string | undefined> | Promise<string | undefined>;
  store(key: string, value: string): Thenable<void> | Promise<void>;
  delete(key: string): Thenable<void> | Promise<void>;
}

export interface QuotaRow {
  provider: string;
  model: string;
  minute_requests: number;
  daily_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  available: boolean;
  reason: string | null;
  retry_at: number | null;
  scope: string;
}

export interface OpsStatus {
  status: string;
  version: string;
  providers: string[];
  catalog_models: number;
  time: number;
  quota: QuotaRow[];
  mode?: string;
  paused?: boolean;
  pinned_model?: string | null;
  gate?: {
    mode: string;
    daily_cap_usd: number;
    spent_today_usd: number;
    remaining_cap_usd: number;
  };
}

export interface DecisionRecord {
  request_id?: string;
  session_id?: string;
  requested_model?: string;
  selected?: { provider?: string; model?: string };
  reason?: string;
  switches?: unknown[];
  created_at?: string;
  at?: string;
  deadline?: { at_risk?: boolean; remaining_seconds?: number } | null;
}

export interface DecisionPayload {
  count: number;
  decisions: DecisionRecord[];
}

export interface ForecastRow {
  provider: string;
  model: string;
  kind: string;
  remaining: number;
  exhausts_at: number | null;
  eta_p50: number | null;
  eta_p90: number | null;
  confidence: string;
  is_estimate: boolean;
}

export interface PlanStep {
  step_id: string;
  title: string;
  provider: string;
  model: string;
  start_iso: string;
  finish_iso: string;
  tokens: number;
  cost_usd: number;
  paid: boolean;
  risk: string;
  reason: string;
  is_estimate: boolean;
}

export interface PlanRisk {
  code: string;
  severity: string;
  message: string;
}

export interface PlanOption {
  code?: string;
  label?: string;
  message?: string;
  action?: string;
}

export interface Plan {
  task: string;
  schedule: PlanStep[];
  eta_p50: number;
  eta_p90: number;
  eta_p50_iso: string;
  eta_p90_iso: string;
  deadline_iso: string;
  confidence: number;
  confidence_label: string;
  risks: PlanRisk[];
  needs_paid: boolean;
  feasible: boolean;
  options: PlanOption[];
  is_estimate: boolean;
  summary: string;
}

export interface SessionInfo {
  user: { email: string; is_admin: boolean } | null;
  csrf: string | null;
  expires_at: number | null;
}

export class GatewayError extends Error {
  constructor(
    message: string,
    readonly status: number = 0,
    readonly code: string = "request_failed",
    readonly hint?: string
  ) {
    super(message);
    this.name = "GatewayError";
  }
}

export function normalizeGatewayUrl(value: string): string {
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new GatewayError(`Invalid gateway URL: ${value}`, 0, "invalid_url");
  }
  if (parsed.protocol !== "http:") {
    throw new GatewayError("The gateway URL must use http://", 0, "invalid_url");
  }
  const host = parsed.hostname.replace(/^\[|\]$/g, "").toLowerCase();
  if (!["127.0.0.1", "localhost", "::1"].includes(host)) {
    throw new GatewayError(
      "Only loopback gateway URLs are allowed (127.0.0.1, localhost, or ::1).",
      0,
      "invalid_url"
    );
  }
  return parsed.origin;
}

function parseCookie(response: Response, name: string): string | null {
  const extended = response.headers as Headers & { getSetCookie?: () => string[] };
  const values = extended.getSetCookie?.() ?? [];
  const raw = values.length > 0 ? values : [response.headers.get("set-cookie") ?? ""];
  for (const header of raw) {
    for (const part of header.split(/,(?=\s*[^;=]+=)/)) {
      const pair = part.trim().split(";", 1)[0] ?? "";
      const index = pair.indexOf("=");
      if (index > 0 && pair.slice(0, index) === name) {
        return decodeURIComponent(pair.slice(index + 1));
      }
    }
  }
  return null;
}

export class GatewayClient {
  private csrf: string | null = null;
  private token: string | null = null;
  private listeners = new Set<(status: OpsStatus | null) => void>();

  constructor(
    private readonly baseUrl: () => string,
    private readonly secrets: SecretStore
  ) {}

  get url(): string {
    return normalizeGatewayUrl(this.baseUrl());
  }

  async restoreSession(): Promise<SessionInfo | null> {
    this.token = (await this.secrets.get(SESSION_KEY)) ?? null;
    this.csrf = (await this.secrets.get(CSRF_KEY)) ?? null;
    if (!this.token) return null;
    try {
      const session = await this.request<SessionInfo>("/v1/ops/auth/session");
      if (session.csrf) await this.setCsrf(session.csrf);
      return session;
    } catch (error) {
      if (error instanceof GatewayError && error.status === 401) {
        await this.signOut();
      }
      return null;
    }
  }

  async signIn(email: string, password: string): Promise<SessionInfo> {
    const response = await this.fetch("/v1/ops/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
      headers: { "content-type": "application/json" },
    });
    const payload = (await this.readJson(response)) as SessionInfo & { csrf?: string };
    const token = parseCookie(response, "ops_session");
    if (!token) {
      throw new GatewayError("The gateway did not return a local session.", 0, "no_session");
    }
    this.token = token;
    await this.secrets.store(SESSION_KEY, token);
    await this.secrets.store(EMAIL_KEY, email);
    if (payload.csrf) await this.setCsrf(payload.csrf);
    return payload;
  }

  async signOut(): Promise<void> {
    this.token = null;
    this.csrf = null;
    await this.secrets.delete(SESSION_KEY);
    await this.secrets.delete(CSRF_KEY);
    await this.secrets.delete(EMAIL_KEY);
  }

  async email(): Promise<string | null> {
    return (await this.secrets.get(EMAIL_KEY)) ?? null;
  }

  async status(): Promise<OpsStatus> {
    const status = await this.request<OpsStatus>("/v1/ops/status");
    for (const listener of this.listeners) listener(status);
    return status;
  }

  async decisions(limit = 10): Promise<DecisionPayload> {
    return this.request<DecisionPayload>(`/v1/ops/decisions?limit=${Math.max(1, limit)}`);
  }

  async forecast(): Promise<ForecastRow[]> {
    const payload = await this.request<{ forecasts: ForecastRow[] }>("/v1/ops/forecast");
    return payload.forecasts ?? [];
  }

  async models(): Promise<string[]> {
    const payload = await this.request<{ data?: Array<{ id?: string }> }>("/v1/models");
    return (payload.data ?? [])
      .map((item) => item.id)
      .filter((id): id is string => typeof id === "string" && !id.includes("/"));
  }

  async plan(task: string, deadline: string, taskType?: string): Promise<Plan> {
    return this.request<Plan>("/v1/ops/plan", {
      method: "POST",
      body: JSON.stringify({
        task,
        deadline,
        ...(taskType ? { task_type: taskType } : {}),
      }),
    });
  }

  async studioAction(action: string, model?: string): Promise<unknown> {
    if (!this.token) {
      throw new GatewayError(
        "Sign in to change the gateway from the editor.",
        401,
        "unauthorized",
        "Run 'Ops: Sign in' first. Studio actions use the local account; provider keys are never stored."
      );
    }
    return this.request("/v1/ops/studio/actions", {
      method: "POST",
      body: JSON.stringify({ action, ...(model ? { model } : {}) }),
    });
  }

  async setMode(mode: string): Promise<unknown> {
    if (!this.token) {
      throw new GatewayError(
        "Sign in to change the gateway from the editor.",
        401,
        "unauthorized",
        "Run 'Ops: Sign in' first. Studio settings use the local account; provider keys are never stored."
      );
    }
    return this.request("/v1/ops/studio/settings", {
      method: "PUT",
      body: JSON.stringify({ mode }),
    });
  }

  onStatus(listener: (status: OpsStatus | null) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  async *events(signal: AbortSignal): AsyncGenerator<Record<string, unknown>> {
    const headers = this.headers();
    let response: Response;
    try {
      response = await fetch(`${this.url}/v1/ops/events`, { headers, signal });
    } catch (error) {
      throw this.networkError(error);
    }
    if (response.status === 401) {
      throw new GatewayError("Live events need a local sign-in.", 401, "unauthorized");
    }
    if (!response.ok || !response.body) {
      throw new GatewayError(`Live events failed (${response.status}).`, response.status, "event_error");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (!signal.aborted) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const chunk = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const data = chunk
          .split("\n")
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trim())
          .join("\n");
        if (data) {
          try {
            yield JSON.parse(data) as Record<string, unknown>;
          } catch {
            continue;
          }
        }
        boundary = buffer.indexOf("\n\n");
      }
    }
  }

  private async setCsrf(value: string): Promise<void> {
    this.csrf = value;
    await this.secrets.store(CSRF_KEY, value);
  }

  private headers(): Record<string, string> {
    const headers: Record<string, string> = { accept: "application/json" };
    if (this.token) headers.cookie = `ops_session=${encodeURIComponent(this.token)}`;
    if (this.csrf) headers["x-ops-csrf"] = this.csrf;
    return headers;
  }

  private async fetch(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = { ...this.headers(), ...(init.headers as Record<string, string> | undefined) };
    let response: Response;
    try {
      response = await fetch(`${this.url}${path}`, {
        ...init,
        headers,
        signal: init.signal ?? AbortSignal.timeout(8000),
      });
    } catch (error) {
      throw this.networkError(error);
    }
    return response;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await this.fetch(path, init);
    if (!response.ok) {
      const payload = (await this.readJson(response)) as {
        error?: { message?: string; code?: string };
      } | null;
      const message = payload?.error?.message ?? `Gateway request failed (${response.status}).`;
      const code = payload?.error?.code ?? String(response.status);
      let hint: string | undefined;
      if (response.status === 401) hint = "Run 'Ops: Sign in' or start the gateway with Studio.";
      if (response.status === 409) hint = "Resume the session in Studio, then retry.";
      throw new GatewayError(message, response.status, code, hint);
    }
    if (response.status === 204) return undefined as T;
    return (await this.readJson(response)) as T;
  }

  private async readJson(response: Response): Promise<unknown> {
    const text = await response.text();
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch {
      throw new GatewayError("The gateway returned a non-JSON response.", response.status, "bad_json");
    }
  }

  private networkError(error: unknown): GatewayError {
    const detail = error instanceof Error ? error.message : String(error);
    return new GatewayError(
      "The Ops gateway is unreachable.",
      0,
      "network_error",
      `Start it with 'Ops: Start gateway' or 'ops serve'. Details: ${detail}`
    );
  }
}
