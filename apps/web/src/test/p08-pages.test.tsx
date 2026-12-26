import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ToastProvider } from "../components/Toaster";
import { ThemeProvider } from "../lib/theme";
import { api } from "../lib/api";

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

const COMPARISON = {
  comparison_id: "lab-abc123def456",
  at: new Date().toISOString(),
  task_sha256: "a".repeat(64),
  task_chars: 24,
  session_id: null,
  workspace_id: "ws-1",
  mode: "free_only",
  max_tokens: 32,
  compared: 1,
  measured: true,
  is_estimate: false,
  results: [
    {
      provider: "mock",
      model: "mock/tiny",
      status: "ok",
      reason: "completed",
      latency_ms: 12.5,
      prompt_tokens: 8,
      completion_tokens: 4,
      total_tokens: 12,
      cost_usd: 0,
      output_chars: 14,
      output_sha256: "b".repeat(16),
      finish_reason: "stop",
      error_kind: null,
      measured: true,
      is_estimate: false,
    },
    {
      provider: "paid",
      model: "paid/large",
      status: "blocked",
      reason: "free_only excludes paid model",
      latency_ms: null,
      prompt_tokens: 0,
      completion_tokens: 0,
      total_tokens: 0,
      cost_usd: 0,
      output_chars: 0,
      output_sha256: null,
      finish_reason: null,
      error_kind: null,
      measured: false,
      is_estimate: false,
    },
  ],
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

afterEach(() => {
  vi.restoreAllMocks();
  api.setCsrf(null);
});

describe("Quota page", () => {
  it("shows tracked usage, reset windows, and labelled forecasts from the dashboard", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
      }
      if (url.includes("/v1/ops/auth/session")) {
        return jsonResponse({ user: USER, csrf: "csrf", expires_at: 99, onboarding: {}, settings: {}, members: [] });
      }
      if (url.includes("/v1/ops/studio/dashboard")) {
        return jsonResponse({
          mode: "free_only",
          gate: { daily_cap_usd: 0 },
          quotas: [
            {
              provider: "mock",
              model: "mock/tiny",
              available: true,
              reason: "ok",
              requests_used: 3,
              requests_limit: 10,
              tokens_used: 120,
              tokens_limit: 1000,
              next_reset: Math.floor(Date.now() / 1000) + 3600,
              retry_at: null,
              reset_rule: "daily",
              confidence: "high",
              is_estimate: true,
            },
          ],
          forecasts: [
            {
              provider: "mock",
              model: "mock/tiny",
              kind: "exhaustion",
              remaining: 7,
              eta_p50: Date.now() / 1000 + 1800,
              eta_p90: Date.now() / 1000 + 3600,
              probability_before_reset: 0.25,
              cold_start: false,
              is_estimate: true,
            },
          ],
          savings: { remaining_cap_usd: 0, spent_today_usd: 0, is_estimate: true },
          circuits: [],
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/quota");

    expect(await screen.findByRole("heading", { name: "Usage & Quotas" })).toBeInTheDocument();
    expect(await screen.findByText("mock/tiny")).toBeInTheDocument();
    expect(screen.getByText("3 / 10")).toBeInTheDocument();
    expect(screen.getByText("available")).toBeInTheDocument();
    expect(screen.getAllByText("estimate").length).toBeGreaterThan(0);
    expect(screen.getByText(/Free only/)).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
  });

  it("shows a gateway error callout when the dashboard is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
      }
      if (url.includes("/v1/ops/auth/session")) {
        return jsonResponse({ user: USER, csrf: "csrf", expires_at: 99, onboarding: {}, settings: {}, members: [] });
      }
      return jsonResponse({ error: { message: "offline", code: "unavailable" } }, 503);
    });
    renderRoute("/quota");
    expect(await screen.findByText("Quota map unavailable")).toBeInTheDocument();
  });
});

describe("Router Lab page", () => {
  it("redirects signed-out users to onboarding before comparing models", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: false, user: null });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });
    renderRoute("/router");
    expect(await screen.findByRole("heading", { name: "Onboarding" })).toBeInTheDocument();
  });

  it("runs a measured comparison with CSRF and renders circuits and decisions", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        calls.push({ url, init });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-abc",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/studio/router/lab")) {
          return jsonResponse({
            comparisons: [],
            circuits: [
              {
                provider: "mock",
                model: "mock/flaky",
                failures: 3,
                open_until: null,
                is_open: true,
                retry_in_seconds: 12.5,
              },
            ],
            measured: true,
            is_estimate: false,
          });
        }
        if (url.includes("/v1/ops/studio/router/compare")) {
          return jsonResponse(COMPARISON);
        }
        if (url.includes("/v1/ops/studio/dashboard")) {
          return jsonResponse({
            circuits: [],
            quota: [],
            forecasts: [],
            decisions: [
              {
                timestamp: new Date().toISOString(),
                selected: { provider: "mock", model: "mock/tiny" },
                attempts: 2,
                retries: 1,
                reason: "lowest cost",
                plain_reason: "Chose mock/tiny: lowest cost. No prompt content is stored.",
              },
            ],
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/router");

    expect(await screen.findByRole("heading", { name: "Measured comparison" })).toBeInTheDocument();
    expect(await screen.findByText("open")).toBeInTheDocument();
    expect(await screen.findByText("mock/mock/tiny")).toBeInTheDocument();

    await userEvent.type(
      screen.getByLabelText("Task"),
      "Explain the retry loop in one sentence.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Run comparison" }));

    expect(await screen.findByText("Latest measured comparison")).toBeInTheDocument();
    expect(screen.getAllByText(/lab-abc123def456/).length).toBeGreaterThan(0);
    expect(screen.getByText("12.5 ms")).toBeInTheDocument();
    expect(screen.getByText("free_only excludes paid model")).toBeInTheDocument();
    expect(
      await screen.findByText("Comparison lab-abc123def456 recorded."),
    ).toBeInTheDocument();

    const post = calls.find((call) => call.url.includes("/router/compare"));
    expect(post).toBeDefined();
    const headers = new Headers(post?.init.headers);
    expect(headers.get("x-ops-csrf")).toBe("csrf-abc");
    const sent = JSON.parse(String(post?.init.body)) as { task: string; max_tokens: number };
    expect(sent.task).toBe("Explain the retry loop in one sentence.");
    expect(sent.max_tokens).toBe(32);
    expect(within(document.body).queryByText(/completions are not stored/)).toBeInTheDocument();
  });

  it("shows an explainable routing decision from the optimizer endpoint", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        calls.push({ url, init });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-abc",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/studio/router/lab")) {
          return jsonResponse({
            comparisons: [],
            circuits: [],
            measured: true,
            is_estimate: false,
          });
        }
        if (url.includes("/v1/ops/studio/dashboard")) {
          return jsonResponse({ circuits: [], decisions: [] });
        }
        if (url.endsWith("/v1/ops/optimizer/route")) {
          return jsonResponse({
            selected_model: "mock/strong",
            selected_provider: "mock",
            confidence: 0.9,
            classification: {
              category: "testing",
              task_type: "tests",
              confidence: 0.9,
              complexity: 0.2,
            },
            eligible_models: [
              {
                model_id: "mock/strong",
                provider: "mock",
                total_score: 0.812,
                components: { expected_quality: 0.95, context_compatibility: 0.99 },
                hard_requirements_met: true,
                explanation: "Selected based on overall score",
              },
            ],
            excluded_models: [],
            policy: "balanced",
            fallback_used: false,
            fallback_reason: null,
            estimated_cost: null,
            estimated_latency_ms: 30,
            quota_info: {},
            decision_timestamp: new Date().toISOString(),
            explanation: "Selected mock/strong (mock)",
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/router");

    expect(
      await screen.findByRole("heading", { name: "Intelligent routing preview" }),
    ).toBeInTheDocument();
    await userEvent.type(
      screen.getByLabelText("Routing task"),
      "Refactor the parser and add unit tests.",
    );
    await userEvent.selectOptions(screen.getByLabelText("Routing policy"), "balanced");
    await userEvent.click(screen.getByRole("button", { name: "Explain route" }));

    expect((await screen.findAllByText("mock/strong")).length).toBeGreaterThan(0);
    expect(screen.getByText("testing · tests")).toBeInTheDocument();
    expect(screen.getByText("Selected mock/strong (mock)")).toBeInTheDocument();
    expect(screen.getByText("0.812")).toBeInTheDocument();

    const post = calls.find((call) => call.url.endsWith("/v1/ops/optimizer/route"));
    expect(post).toBeDefined();
    expect(JSON.parse(String(post?.init.body))).toEqual({
      task_description: "Refactor the parser and add unit tests.",
      policy: "balanced",
    });
  });

  it("executes a routed request with fallback details and routing history", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        calls.push({ url, init });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-exec",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/studio/router/lab")) {
          return jsonResponse({ comparisons: [], circuits: [], measured: true, is_estimate: false });
        }
        if (url.includes("/v1/ops/studio/dashboard")) {
          return jsonResponse({ circuits: [], decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/decisions?")) {
          return jsonResponse({
            decisions: [
              {
                timestamp: new Date().toISOString(),
                selected: { provider: "mock", model: "mock/mid" },
                attempts: 2,
                retries: 1,
                switches: ["mock/strong:rate_limit"],
                fallback_used: true,
                fallback_reason: "mock/strong failed (rate_limit)",
                reason: "fallback selected",
                plain_reason: "Executed mock/mid via mock; fallback: mock/strong failed (rate_limit)",
              },
            ],
          });
        }
        if (url.includes("/v1/ops/optimizer/evaluations?")) {
          return jsonResponse({
            evaluations: [],
            total: 0,
            limit: 10,
            offset: 0,
            has_more: false,
          });
        }
        if (url.endsWith("/v1/ops/optimizer/route")) {
          return jsonResponse({
            request_id: "req-exec-1",
            selected_model: "mock/mid",
            selected_provider: "mock",
            confidence: 0.8,
            classification: {
              category: "testing",
              task_type: "tests",
              confidence: 0.8,
              complexity: 0.3,
            },
            eligible_models: [],
            excluded_models: [],
            policy: "manual",
            fallback_used: true,
            fallback_reason: "mock/strong failed (rate_limit)",
            estimated_cost: 0,
            estimated_latency_ms: 15,
            quota_info: {},
            decision_timestamp: new Date().toISOString(),
            explanation: "Selected mock/mid (mock); fallback: provider failure",
            execution: {
              request_id: "req-exec-1",
              provider: "mock",
              model: "mock/mid",
              provider_model: "mock/mid",
              attempts: 2,
              retries: 1,
              switches: ["mock/strong:rate_limit"],
              usage: { total_tokens: 24 },
              content: "mock execution output",
              finish_reason: "stop",
              failures: [
                {
                  provider: "mock",
                  model: "mock/strong",
                  kind: "rate_limit",
                  message: "mock failed: injected rate_limit failure",
                },
              ],
            },
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/router");

    expect(await screen.findByRole("heading", { name: "Routing history" })).toBeInTheDocument();
    expect(await screen.findByText("mock/strong:rate_limit")).toBeInTheDocument();
    expect(await screen.findByText("No evaluations recorded")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Routing task"), "Fix the flaky parser test");
    await userEvent.selectOptions(screen.getByLabelText("Routing policy"), "manual");
    await userEvent.type(screen.getByLabelText("Preferred model"), "mock/strong");
    await userEvent.selectOptions(screen.getByLabelText("Execution"), "execute");
    await userEvent.click(screen.getByRole("button", { name: "Execute route" }));

    expect(await screen.findByText("Execution result")).toBeInTheDocument();
    expect(await screen.findByText("mock execution output")).toBeInTheDocument();
    expect(screen.getByText(/estimated cost \$0\.00/)).toBeInTheDocument();
    expect(
      screen.getByText(/mock\/strong: rate_limit — mock failed: injected rate_limit failure/),
    ).toBeInTheDocument();
    expect(await screen.findByText("Executed mock/mid via mock; fallback: mock/strong failed (rate_limit)")).toBeInTheDocument();

    const post = calls.find((call) => call.url.endsWith("/v1/ops/optimizer/route"));
    expect(post).toBeDefined();
    expect(new Headers(post?.init.headers).get("x-ops-csrf")).toBe("csrf-exec");
    expect(JSON.parse(String(post?.init.body))).toEqual({
      task_description: "Fix the flaky parser test",
      policy: "manual",
      preferred_model: "mock/strong",
      execute: true,
    });
  });

  it("runs a mock evaluation and displays persisted history and per-case results", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const evaluationRecord = {
      eval_id: "eval_new",
      task_type: "code_generation",
      benchmark_version: "benchmarks-v1",
      status: "completed",
      live: false,
      models: [{ model_id: "mock/strong", provider: "mock" }],
      summary: {
        total_cases: 2,
        models_evaluated: 1,
        avg_success_rate: 0.5,
        avg_correctness: 0.8,
        avg_latency_ms: 30,
        total_cost_usd: null,
      },
      error: null,
      created_at: new Date().toISOString(),
      started_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      result_count: 2,
      workspace_id: "ws-1",
      user_id: "u1",
    };
    const results = [
      {
        task_id: "coding_fizzbuzz",
        model_id: "mock/strong",
        provider: "mock",
        success: true,
        correctness_score: 0.95,
        tool_success: false,
        latency_ms: 30,
        cost_usd: null,
        error_message: null,
        output_hash: "a".repeat(64),
      },
      {
        task_id: "coding_sort",
        model_id: "mock/strong",
        provider: "mock",
        success: false,
        correctness_score: 0.65,
        tool_success: false,
        latency_ms: 30,
        cost_usd: null,
        error_message: "Mock evaluation failure",
        output_hash: "b".repeat(64),
      },
    ];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        calls.push({ url, init });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-eval",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/studio/router/lab")) {
          return jsonResponse({ comparisons: [], circuits: [], measured: true, is_estimate: false });
        }
        if (url.includes("/v1/ops/studio/dashboard")) {
          return jsonResponse({ circuits: [], decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/decisions?")) {
          return jsonResponse({ decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/evaluations?")) {
          return jsonResponse({
            evaluations: [
              {
                ...evaluationRecord,
                eval_id: "eval_old",
                completed_at: new Date().toISOString(),
              },
            ],
            total: 1,
            limit: 10,
            offset: 0,
            has_more: false,
          });
        }
        if (url.endsWith("/v1/ops/optimizer/evaluate")) {
          return jsonResponse({ ...evaluationRecord, results });
        }
        if (url.endsWith("/v1/ops/optimizer/evaluations/eval_new/results")) {
          return jsonResponse({
            eval_id: "eval_new",
            task_type: "code_generation",
            benchmark_version: "benchmarks-v1",
            status: "completed",
            summary: evaluationRecord.summary,
            error: null,
            results,
            total: 2,
            limit: 2,
            offset: 0,
            has_more: false,
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/router");

    expect(await screen.findByText("eval_old")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Evaluation task type"), "code_generation");
    await userEvent.type(
      screen.getByLabelText("Evaluation models"),
      "mock/strong, mock/mid",
    );
    await userEvent.click(screen.getByRole("button", { name: "Run evaluation" }));

    expect(await screen.findByText("Evaluation results · eval_new")).toBeInTheDocument();
    expect(await screen.findByText("coding_fizzbuzz")).toBeInTheDocument();
    expect(await screen.findByText("coding_sort")).toBeInTheDocument();
    expect(await screen.findByText("Mock evaluation failure")).toBeInTheDocument();
    expect(screen.getByText(/avg success 0\.5 · avg correctness 0\.8/)).toBeInTheDocument();

    const post = calls.find((call) => call.url.endsWith("/v1/ops/optimizer/evaluate"));
    expect(post).toBeDefined();
    expect(new Headers(post?.init.headers).get("x-ops-csrf")).toBe("csrf-eval");
    expect(JSON.parse(String(post?.init.body))).toEqual({
      task_type: "code_generation",
      model_ids: ["mock/strong", "mock/mid"],
    });
  });

  it("shows evaluation history loading and error states", async () => {
    let release: (value: Response) => void = () => undefined;
    const pending = new Promise<Response>((resolve) => {
      release = resolve;
    });
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-eval",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/studio/router/lab")) {
          return jsonResponse({ comparisons: [], circuits: [], measured: true, is_estimate: false });
        }
        if (url.includes("/v1/ops/studio/dashboard")) {
          return jsonResponse({ circuits: [], decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/decisions?")) {
          return jsonResponse({ decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/evaluations?")) {
          return pending;
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/router");
    expect(await screen.findByText("Loading evaluations")).toBeInTheDocument();
    await act(async () => {
      release(
        jsonResponse(
          { error: { message: "evaluation store offline", code: "server_error" } },
          503,
        ),
      );
    });
    expect(await screen.findByText("Evaluations unavailable")).toBeInTheDocument();
    expect(screen.getByText(/evaluation store offline/)).toBeInTheDocument();
  });

  it("shows evaluation result loading and error states", async () => {
    let release: (value: Response) => void = () => undefined;
    const pending = new Promise<Response>((resolve) => {
      release = resolve;
    });
    const record = {
      eval_id: "eval_old",
      task_type: "code_generation",
      benchmark_version: "benchmarks-v1",
      status: "completed",
      live: false,
      models: [{ model_id: "mock/strong", provider: "mock" }],
      summary: null,
      error: null,
      created_at: new Date().toISOString(),
      started_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      result_count: 1,
      workspace_id: "ws-1",
      user_id: "u1",
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-eval",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/studio/router/lab")) {
          return jsonResponse({ comparisons: [], circuits: [], measured: true, is_estimate: false });
        }
        if (url.includes("/v1/ops/studio/dashboard")) {
          return jsonResponse({ circuits: [], decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/decisions?")) {
          return jsonResponse({ decisions: [] });
        }
        if (url.includes("/v1/ops/optimizer/evaluations?")) {
          return jsonResponse({
            evaluations: [record],
            total: 1,
            limit: 10,
            offset: 0,
            has_more: false,
          });
        }
        if (url.endsWith("/v1/ops/optimizer/evaluations/eval_old/results")) {
          return pending;
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderRoute("/router");
    const trigger = await screen.findByRole("button", { name: "eval_old" });
    await userEvent.click(trigger);
    expect(await screen.findByText("Loading evaluation results")).toBeInTheDocument();
    await act(async () => {
      release(
        jsonResponse(
          { error: { message: "result storage offline", code: "server_error" } },
          503,
        ),
      );
    });
    expect(await screen.findByText("Evaluation results unavailable")).toBeInTheDocument();
    expect(screen.getByText(/result storage offline/)).toBeInTheDocument();
  });
});
