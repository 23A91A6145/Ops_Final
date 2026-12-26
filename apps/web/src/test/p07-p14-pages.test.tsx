import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ToastProvider } from "../components/Toaster";
import { api } from "../lib/api";
import { ThemeProvider } from "../lib/theme";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const USER = {
  id: "u1",
  email: "dev@example.com",
  is_admin: true,
  role: "owner",
  workspace_id: "ws-1",
  email_verified: true,
};

const SESSION = {
  user: USER,
  csrf: "csrf-pages",
  expires_at: 99,
  onboarding: {},
  settings: {},
  members: [],
};

const PROVIDERS = {
  items: [
    {
      id: "mock",
      kind: "mock",
      enabled: true,
      free: true,
      model_count: 1,
      capabilities: { tools: true, vision: false },
    },
  ],
  next_cursor: null,
  limit: 50,
  total: 1,
};

const MODELS = {
  items: [
    {
      id: "mock/tiny",
      provider: "mock",
      context_window: 32000,
      tools: true,
      free: true,
      price_in: 0.5,
      price_out: 1.5,
      capabilities: { coding: true, vision: false },
    },
  ],
  next_cursor: null,
  limit: 200,
  total: 1,
};

const SETTINGS = {
  settings: { telemetry_opt_in: false },
  mode: "free_only",
  gate: {},
  privacy: {},
  providers: [{ id: "mock", kind: "mock", enabled: true, key_present: false }],
};

const ANALYTICS = {
  schema: "ops.analytics.v1",
  days: 7,
  totals: { requests: 12, verified_attempts: 4, switches: 3, models: 2 },
  success_by_task_model: [
    {
      task_type: "coding",
      model: "mock/tiny",
      attempts: 4,
      successes: 3,
      success_rate: 0.75,
    },
  ],
  switches_over_time: [{ date: "2026-12-19", requests: 12, switches: 3, sessions: 2 }],
  quota_utilisation: [
    {
      provider: "mock",
      model: "mock/tiny",
      requests_used: 3,
      requests_limit: 10,
      utilisation: 0.3,
      available: true,
      is_estimate: true,
    },
  ],
  savings: {
    saved_cost_usd: 1.25,
    actual_cost_usd: 0.25,
    tokens: 1500,
    diverted_tokens: 1200,
    calls: 12,
    baseline_model: "paid/large",
    method: "counterfactual baseline",
    is_estimate: true,
  },
  eta_accuracy: {
    samples: 2,
    mean_absolute_error_minutes: 3.5,
    note: "measured from recorded runs",
    is_estimate: true,
  },
  is_estimate: true,
};

const REPORTS = {
  days: 7,
  savings: ANALYTICS.savings,
  calibration: { metrics: { brier: 0.12, samples: 4 }, method: "beta-binomial" },
  is_estimate: true,
};

const PLAN = {
  task: "Fix failing tests",
  now: 1_800_000_000,
  deadline: 1_800_007_200,
  deadline_iso: "2027-01-15T12:00:00+00:00",
  schedule: [
    {
      step_id: "step-1",
      step_type: "coding",
      title: "Fix failing tests",
      provider: "mock",
      model: "mock/tiny",
      start: 1_800_000_000,
      finish: 1_800_000_120,
      start_iso: "2027-01-15T10:00:00+00:00",
      finish_iso: "2027-01-15T10:02:00+00:00",
      tokens: 1500,
      cost_usd: 0,
      paid: false,
      waited_seconds: 0,
      risk: "low",
      reason: "local free model",
      is_estimate: true,
    },
  ],
  estimates: [],
  eta_p50: 1_800_000_120,
  eta_p90: 1_800_000_240,
  eta_p50_iso: "2027-01-15T10:02:00+00:00",
  eta_p90_iso: "2027-01-15T10:04:00+00:00",
  confidence: 0.8,
  confidence_label: "high",
  risks: [{ code: "buffer", severity: "medium", message: "Buffer under 10 minutes" }],
  needs_paid: false,
  feasible: true,
  options: ["Add a small buffer"],
  is_estimate: true,
  summary: "estimate: on time; eta p50 120 / p90 240; confidence high",
};

function renderRoute(path: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <ThemeProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  api.setCsrf(null);
});

afterEach(() => {
  vi.restoreAllMocks();
  delete (navigator as unknown as { clipboard?: unknown }).clipboard;
});

describe("Models page", () => {
  it("shows providers, models, capabilities, and key status from the typed API", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
      }
      if (url.endsWith("/v1/ops/auth/session")) {
        return jsonResponse(SESSION);
      }
      if (url.endsWith("/v1/ops/version")) {
        return jsonResponse({ version: "0.1.0-test" });
      }
      if (url.endsWith("/v1/ops/studio/settings")) {
        return jsonResponse(SETTINGS);
      }
      if (url.endsWith("/api/v1/providers")) {
        return jsonResponse(PROVIDERS);
      }
      if (url.startsWith("/api/v1/models")) {
        return jsonResponse(MODELS);
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/models");

    expect(await screen.findByRole("heading", { name: "Models" })).toBeInTheDocument();
    expect((await screen.findAllByText("mock/tiny")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Tools").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Vision: no").length).toBeGreaterThan(0);
    expect(screen.getByText("0.5 / 1.5")).toBeInTheDocument();
    expect(screen.getByText("key missing")).toBeInTheDocument();
    expect(screen.getAllByText("free").length).toBeGreaterThan(0);
    expect(screen.getByText("Declared capabilities")).toBeInTheDocument();
  });

  it("saves and removes a provider API key with CSRF and never echoes the stored key", async () => {
    const calls: Array<{ url: string; method: string; body: unknown; csrf: string | null }> = [];
    let keySaved = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const headers = new Headers(init.headers);
        const parsed = init.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
        calls.push({ url, method, body: parsed, csrf: headers.get("x-ops-csrf") });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse(SESSION);
        }
        if (url.endsWith("/v1/ops/version")) {
          return jsonResponse({ version: "0.1.0-test" });
        }
        if (url.endsWith("/v1/ops/studio/settings") && method === "GET") {
          return jsonResponse({
            ...SETTINGS,
            providers: [
              { id: "groq", kind: "openai", enabled: false, key_present: keySaved },
              { id: "mock", kind: "mock", enabled: true, key_present: false },
            ],
          });
        }
        if (url.endsWith("/v1/ops/studio/settings") && method === "PUT") {
          const providers = (parsed?.providers ?? {}) as Record<string, { api_key?: string; remove_key?: boolean }>;
          if (providers.groq?.api_key) {
            keySaved = true;
          }
          if (providers.groq?.remove_key) {
            keySaved = false;
          }
          return jsonResponse({
            ...SETTINGS,
            providers: [
              { id: "groq", kind: "openai", enabled: false, key_present: keySaved },
              { id: "mock", kind: "mock", enabled: true, key_present: false },
            ],
          });
        }
        if (url.endsWith("/api/v1/providers")) {
          return jsonResponse({
            items: [
              { id: "groq", kind: "openai", enabled: false, free: true, model_count: 0, capabilities: {} },
              { id: "mock", kind: "mock", enabled: true, free: true, model_count: 1, capabilities: { tools: true } },
            ],
            next_cursor: null,
            limit: 50,
            total: 2,
          });
        }
        if (url.startsWith("/api/v1/models")) {
          return jsonResponse(MODELS);
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/models");

    const input = (await screen.findByLabelText("API key for groq")) as HTMLInputElement;
    expect(input.value).toBe("");
    await userEvent.type(input, "gsk-test-secret");
    await userEvent.click(screen.getByRole("button", { name: "Save key" }));

    await waitFor(() => {
      const put = calls.find((call) => call.method === "PUT");
      expect(put?.url).toBe("/v1/ops/studio/settings");
      expect(put?.csrf).toBe("csrf-pages");
      expect(put?.body).toEqual({ providers: { groq: { api_key: "gsk-test-secret" } } });
    });
    expect(await screen.findByText("API key saved for groq.")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("gsk-test-secret")).not.toBeInTheDocument();
    expect((await screen.findAllByText("key stored")).length).toBeGreaterThan(0);

    await userEvent.click(await screen.findByRole("button", { name: "Remove key" }));
    await waitFor(() => {
      const puts = calls.filter((call) => call.method === "PUT");
      expect(puts[1]?.body).toEqual({ providers: { groq: { remove_key: true } } });
    });
    expect(await screen.findByText("API key removed for groq.")).toBeInTheDocument();
  });
});

describe("Planner page", () => {
  it("posts a CSRF-protected plan request and renders estimates, risks, and options", async () => {
    const calls: Array<{ url: string; method: string; body: unknown; csrf: string | null }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const headers = new Headers(init.headers);
        calls.push({
          url,
          method,
          body: init.body ? JSON.parse(String(init.body)) : null,
          csrf: headers.get("x-ops-csrf"),
        });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse(SESSION);
        }
        if (url.endsWith("/v1/ops/version")) {
          return jsonResponse({ version: "0.1.0-test" });
        }
        if (url.endsWith("/v1/ops/plan") && method === "POST") {
          return jsonResponse(PLAN);
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/planner");

    expect(await screen.findByRole("heading", { name: "Planner" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Task"), "Fix failing tests");
    fireEvent.change(screen.getByLabelText("Deadline"), {
      target: { value: "2030-01-02T03:04" },
    });
    await userEvent.click(screen.getByLabelText("Private work (forces local or no-training models)"));
    await userEvent.click(screen.getByRole("button", { name: "Generate plan" }));

    expect(await screen.findByText(/Buffer under 10 minutes/)).toBeInTheDocument();
    expect(screen.getByText(/estimate: on time/)).toBeInTheDocument();
    expect(screen.getByText("Add a small buffer")).toBeInTheDocument();
    expect(screen.getByText(/local free model/)).toBeInTheDocument();
    expect(screen.getAllByText("is_estimate").length).toBeGreaterThan(0);

    const post = calls.find((call) => call.url === "/v1/ops/plan" && call.method === "POST");
    expect(post).toBeDefined();
    expect(post?.csrf).toBe("csrf-pages");
    expect(post?.body).toMatchObject({
      task: "Fix failing tests",
      deadline: new Date("2030-01-02T03:04").toISOString(),
      project_root: ".",
      private: true,
    });
  });
});

describe("Insights page", () => {
  it("shows labelled analytics and requires opt-in before building a redacted preview", async () => {
    let telemetryOn = false;
    const calls: Array<{ url: string; method: string; body: unknown; csrf: string | null }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const headers = new Headers(init.headers);
        calls.push({
          url,
          method,
          body: init.body ? JSON.parse(String(init.body)) : null,
          csrf: headers.get("x-ops-csrf"),
        });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse(SESSION);
        }
        if (url.endsWith("/v1/ops/version")) {
          return jsonResponse({ version: "0.1.0-test" });
        }
        if (url.startsWith("/v1/ops/analytics?") && method === "GET") {
          return jsonResponse(ANALYTICS);
        }
        if (url.startsWith("/v1/ops/studio/reports?") && method === "GET") {
          return jsonResponse(REPORTS);
        }
        if (url.endsWith("/v1/ops/studio/settings") && method === "GET") {
          return jsonResponse({
            ...SETTINGS,
            settings: { telemetry_opt_in: telemetryOn },
          });
        }
        if (url.endsWith("/v1/ops/studio/settings") && method === "PUT") {
          const payload = (init.body ? JSON.parse(String(init.body)) : {}) as {
            telemetry_opt_in?: boolean;
          };
          telemetryOn = Boolean(payload.telemetry_opt_in);
          return jsonResponse({ ...SETTINGS, settings: { telemetry_opt_in: telemetryOn } });
        }
        if (url.endsWith("/v1/ops/studio/reports")) {
          return jsonResponse(REPORTS);
        }
        if (url.startsWith("/v1/ops/analytics/export-preview") && method === "POST") {
          return jsonResponse({
            schema: "ops.telemetry-preview.v1",
            generated_at: "2026-12-19T12:00:00+00:00",
            opt_in: true,
            is_estimate: true,
            days: 7,
            totals: ANALYTICS.totals,
            success_by_task_model: ANALYTICS.success_by_task_model,
            switches_over_time: ANALYTICS.switches_over_time,
            quota_utilisation: ANALYTICS.quota_utilisation,
            savings: ANALYTICS.savings,
            eta_accuracy: ANALYTICS.eta_accuracy,
            redactions: ["prompt text", "API keys and authorization headers"],
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/insights");

    expect(await screen.findByRole("heading", { name: "Activity" })).toBeInTheDocument();
    expect(await screen.findByText("$1.25")).toBeInTheDocument();
    expect(screen.getByText("75.0%")).toBeInTheDocument();
    expect(screen.getByText("30.0%")).toBeInTheDocument();
    expect(screen.getByText(/Method: beta-binomial/)).toBeInTheDocument();
    expect(screen.getByText("counterfactual baseline")).toBeInTheDocument();
    expect(screen.getByText(/opt-in off/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Enable telemetry opt-in" }));

    await waitFor(() => {
      const put = calls.find(
        (call) => call.url === "/v1/ops/studio/settings" && call.method === "PUT",
      );
      expect(put?.csrf).toBe("csrf-pages");
      expect(put?.body).toEqual({ telemetry_opt_in: true });
    });

    const build = await screen.findByRole("button", { name: "Build preview" });
    await userEvent.click(build);

    expect((await screen.findAllByText(/ops.telemetry-preview.v1/)).length).toBeGreaterThan(0);
    expect(await screen.findByText(/redacted fields: prompt text/)).toBeInTheDocument();
    const preview = calls.find(
      (call) =>
        call.url.startsWith("/v1/ops/analytics/export-preview") && call.method === "POST",
    );
    expect(preview?.url).toBe("/v1/ops/analytics/export-preview?days=7");
    expect(preview?.csrf).toBe("csrf-pages");
  });
});

describe("Extensions page", () => {
  it("shows supported and planned surfaces, the local snippet, and copies connection details", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
      }
      if (url.endsWith("/v1/ops/auth/session")) {
        return jsonResponse(SESSION);
      }
      if (url.endsWith("/v1/ops/version")) {
        return jsonResponse({ version: "0.1.0-test" });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/extensions");

    expect(await screen.findByRole("heading", { name: "Extensions" })).toBeInTheDocument();
    expect((await screen.findAllByText(`${window.location.origin}/v1`)).length).toBeGreaterThan(0);
    expect(screen.getByText("OpenCode")).toBeInTheDocument();
    expect(screen.getAllByText("supported").length).toBeGreaterThan(0);
    expect(screen.getAllByText("planned").length).toBeGreaterThan(0);
    expect(screen.getByText(/No hidden execution/)).toBeInTheDocument();

    const card = screen.getByRole("heading", { name: "Connection details" }).closest("section");
    expect(card).not.toBeNull();
    expect(within(card as HTMLElement).getByText(/"model": "auto"/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Copy JSON" }));

    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
    expect(String(writeText.mock.calls[0][0])).toContain('"model": "auto"');
    expect(await screen.findByText("Connection JSON copied to the clipboard.")).toBeInTheDocument();
  });
});

describe("Settings page", () => {
  it("loads and saves server settings and exports account data", async () => {
    const calls: Array<{ url: string; method: string; body: unknown; csrf: string | null }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const headers = new Headers(init.headers);
        calls.push({
          url,
          method,
          body: init.body ? JSON.parse(String(init.body)) : null,
          csrf: headers.get("x-ops-csrf"),
        });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse(SESSION);
        }
        if (url.endsWith("/v1/ops/version")) {
          return jsonResponse({ version: "0.1.0-test" });
        }
        if (url.endsWith("/v1/ops/studio/settings") && method === "GET") {
          return jsonResponse({
            ...SETTINGS,
            settings: {
              mode: "free_only",
              daily_cap_usd: 2.5,
              private_patterns: ["secret-project"],
              telemetry_opt_in: false,
            },
          });
        }
        if (url.endsWith("/v1/ops/studio/settings") && method === "PUT") {
          return jsonResponse({
            ...SETTINGS,
            settings: {
              mode: "ask_before_paid",
              daily_cap_usd: 5,
              private_patterns: ["secret-project", "internal"],
              telemetry_opt_in: true,
            },
          });
        }
        if (url.endsWith("/v1/ops/account/export") && method === "GET") {
          return jsonResponse({
            schema: "ops.account-export.v1",
            generated_at: "2026-12-20T12:00:00+00:00",
            workspace_id: "ws-1",
            account: USER,
            preferences: { onboarding: {}, settings: { telemetry_opt_in: true } },
            projects: [{ id: "proj-1" }],
            tasks: [{ task_id: "task-1" }],
            memory_entries: [{ entry_id: "mem-1" }, { entry_id: "mem-2" }],
            workflows: [{ workflow: { workflow_id: "wf-1" } }],
            redactions: ["password hashes"],
            is_estimate: false,
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/settings");

    expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument();
    const capInput = (await screen.findByLabelText("Daily paid cap (USD)")) as HTMLInputElement;
    await waitFor(() => expect(capInput.value).toBe("2.5"));
    expect((screen.getByLabelText("Private patterns") as HTMLTextAreaElement).value).toBe(
      "secret-project",
    );

    await userEvent.selectOptions(screen.getByLabelText("Gate mode"), "ask_before_paid");
    await userEvent.clear(capInput);
    await userEvent.type(capInput, "5");
    await userEvent.clear(screen.getByLabelText("Private patterns"));
    await userEvent.type(screen.getByLabelText("Private patterns"), "secret-project\ninternal");
    await userEvent.click(
      screen.getByLabelText("Opt in to redacted telemetry/analytics export previews"),
    );
    await userEvent.click(screen.getByRole("button", { name: "Save server settings" }));

    await waitFor(() => {
      const put = calls.find(
        (call) => call.url === "/v1/ops/studio/settings" && call.method === "PUT",
      );
      expect(put?.csrf).toBe("csrf-pages");
      expect(put?.body).toEqual({
        mode: "ask_before_paid",
        daily_cap_usd: 5,
        private_patterns: ["secret-project", "internal"],
        telemetry_opt_in: true,
      });
    });
    expect(await screen.findByText("Server settings saved.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Export account data" }));
    expect(await screen.findByTestId("export-summary")).toHaveTextContent(
      "1 projects · 1 tasks · 2 memory entries · 1 workflows",
    );
    expect(
      calls.some(
        (call) => call.url === "/v1/ops/account/export" && call.method === "GET",
      ),
    ).toBe(true);
  });
});
