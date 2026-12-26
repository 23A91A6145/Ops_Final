import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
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
  csrf: "csrf-new",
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

const SETTINGS = {
  settings: { telemetry_opt_in: true },
  mode: "free_only",
  gate: { daily_cap_usd: 5 },
  privacy: { telemetry_opt_in: true, private_patterns: ["secret"] },
  providers: [{ id: "mock", kind: "mock", enabled: true, key_present: true }],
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

function baseFetch(url: string, user = USER): Response | null {
  if (url.endsWith("/v1/ops/auth/status")) {
    return jsonResponse({ enabled: true, has_users: true, signed_in: true, user });
  }
  if (url.endsWith("/v1/ops/auth/session")) {
    return jsonResponse({ ...SESSION, user });
  }
  if (url.endsWith("/v1/ops/version")) {
    return jsonResponse({ version: "0.1.0-test" });
  }
  if (url.endsWith("/v1/ops/studio/settings")) {
    return jsonResponse(SETTINGS);
  }
  if (url.includes("/v1/ops/studio/dashboard")) {
    return jsonResponse({ circuits: [], quota: [], forecasts: [], decisions: [], gate: {}, mode: "free_only" });
  }
  return null;
}

beforeEach(() => {
  api.setCsrf(null);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Research page", () => {
  it("validates the URL and renders sanitized snippets from the research endpoint", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const base = baseFetch(url);
      if (base) return base;
      if (url.endsWith("/v1/ops/research") && init?.method === "POST") {
        return jsonResponse({
          query: "reset windows",
          snippets: [
            {
              url: "https://docs.example.com/limits",
              fetched_at: new Date().toISOString(),
              text: "Requests reset every minute.",
            },
          ],
          blocked: [],
          removed_lines: 2,
          cached: false,
          summary: "Rate limits reset each minute.",
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/research");
    expect(await screen.findByRole("heading", { name: "Research" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Query"), "reset windows");
    await user.type(screen.getByLabelText("Documentation URL"), "ftp://docs.example.com/limits");
    await user.click(screen.getByRole("button", { name: "Run research" }));
    expect(await screen.findByText("Only http and https documentation URLs are allowed.")).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith("/api/v1/ops/research", expect.anything());

    await user.clear(screen.getByLabelText("Documentation URL"));
    await user.type(screen.getByLabelText("Documentation URL"), "https://docs.example.com/limits");
    await user.click(screen.getByRole("button", { name: "Run research" }));

    expect(await screen.findByText("Requests reset every minute.")).toBeInTheDocument();
    expect(screen.getByText("Rate limits reset each minute.")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    const researchCall = fetchSpy.mock.calls.find(([url]) => String(url).endsWith("/v1/ops/research"));
    expect(researchCall).toBeTruthy();
    expect(JSON.parse(String(researchCall?.[1]?.body))).toEqual({
      query: "reset windows",
      url: "https://docs.example.com/limits",
    });
  });
});

describe("Providers page", () => {
  it("runs config checks and live probes for admin users", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const base = baseFetch(url);
      if (base) return base;
      if (url.endsWith("/api/v1/providers")) {
        return jsonResponse(PROVIDERS);
      }
      if (url.endsWith("/v1/ops/studio/providers/mock/test") && init?.method === "POST") {
        return jsonResponse({
          provider: "mock",
          enabled: true,
          key_present: false,
          capabilities: { tools: true },
          checked: new Date().toISOString(),
          live: false,
          note: "Configuration is valid.",
          is_estimate: false,
          status: "ok",
          message: "Configuration is valid.",
        });
      }
      if (url.endsWith("/v1/ops/studio/providers/mock/probe") && init?.method === "POST") {
        return jsonResponse({
          provider: "mock",
          enabled: true,
          key_present: false,
          capabilities: { tools: true },
          checked: new Date().toISOString(),
          live: true,
          note: "Model list retrieved.",
          is_estimate: false,
          status: "ok",
          message: "Model list retrieved.",
          model_count: 1,
          models_written: 1,
          models: ["mock/tiny"],
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/providers");
    expect(await screen.findByRole("heading", { name: "Providers" })).toBeInTheDocument();
    expect(await screen.findByText("mock")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Check config" }));
    expect(await screen.findByText("config check")).toBeInTheDocument();
    expect(screen.getByText("Configuration is valid.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Probe models" }));
    expect(await screen.findByText("live model-list probe")).toBeInTheDocument();
    expect(screen.getByText("Model list retrieved.")).toBeInTheDocument();
    expect(screen.getByText("mock/tiny")).toBeInTheDocument();
    const call = fetchSpy.mock.calls.find(([url]) => String(url).endsWith("/probe"));
    expect(call?.[1]?.method).toBe("POST");
  });

  it("hides provider checks for non-admin members", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const base = baseFetch(url, { ...USER, is_admin: false, role: "member" });
      if (base) return base;
      if (url.endsWith("/api/v1/providers")) {
        return jsonResponse(PROVIDERS);
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/providers");
    expect(await screen.findByText(/Provider checks require an admin or owner role/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check config" })).not.toBeInTheDocument();
  });
});

describe("Security page", () => {
  it("loads workspace members, privacy controls, and audit events for admins", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const base = baseFetch(url);
      if (base) return base;
      if (url.endsWith("/v1/ops/auth/members")) {
        return jsonResponse({
          workspace_id: "ws-1",
          members: [{ ...USER, role: "owner" }],
        });
      }
      if (url.includes("/v1/ops/auth/audit")) {
        return jsonResponse({
          workspace_id: "ws-1",
          events: [
            {
              id: "evt-1",
              workspace_id: "ws-1",
              actor_id: "u1",
              action: "auth.login",
              target: "dev@example.com",
              metadata: {},
              created_at: Date.now() / 1000,
            },
          ],
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/security");
    expect(await screen.findByRole("heading", { name: "Security" })).toBeInTheDocument();
    expect(await screen.findByText("auth.login")).toBeInTheDocument();
    expect(screen.getAllByText("dev@example.com").length).toBeGreaterThan(0);
    expect(screen.getByText("$5.00")).toBeInTheDocument();
    expect(screen.getByText("enabled")).toBeInTheDocument();
  });

  it("restricts audit and member data for non-admin members", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const base = baseFetch(url, { ...USER, is_admin: false, role: "member" });
      if (base) return base;
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/security");
    expect(await screen.findByText("Member management is restricted to workspace admins and owners.")).toBeInTheDocument();
    expect(screen.getAllByText("Audit history is restricted to workspace admins and owners.").length).toBeGreaterThan(0);
    expect(screen.queryByText("auth.login")).not.toBeInTheDocument();
  });
});

describe("Benchmarks page", () => {
  it("aggregates recorded comparisons into a measured model summary", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const base = baseFetch(url);
      if (base) return base;
      if (url.includes("/v1/ops/studio/router/lab")) {
        return jsonResponse({
          comparisons: [
            {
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
                  latency_ms: 40,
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
              ],
            },
          ],
          circuits: [],
          measured: true,
          is_estimate: false,
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/benchmarks");
    expect(await screen.findByRole("heading", { name: "Benchmarks" })).toBeInTheDocument();
    expect(await screen.findByText("lab-abc123def456")).toBeInTheDocument();
    expect(screen.getAllByText("40 ms").length).toBeGreaterThan(0);
    expect(screen.getByText("measured")).toBeInTheDocument();
  });

  it("renders Data Hub provenance and stale warnings separately from measured lab data", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const base = baseFetch(url);
      if (base) return base;
      if (url.includes("/v1/ops/studio/router/lab")) {
        return jsonResponse({ comparisons: [], circuits: [], measured: false, is_estimate: false });
      }
      if (url.includes("/v1/ops/hub/stale")) {
        return jsonResponse({
          scope: "global_catalog",
          as_of: "2026-12-22",
          thresholds: { price: 7 },
          items: [],
          total: 2,
          limit: 10,
          offset: 0,
        });
      }
      if (url.includes("/v1/ops/hub/runs")) {
        return jsonResponse({
          scope: "global_catalog",
          items: [
            {
              run_id: "run-1",
              started_at: new Date().toISOString(),
              finished_at: new Date().toISOString(),
              collector: "bench",
              status: "ok",
              items_seen: 3,
              items_written: 3,
              error: null,
            },
          ],
          total: 1,
          limit: 10,
          offset: 0,
        });
      }
      if (url.includes("/v1/ops/hub/provenance/")) {
        return jsonResponse({
          scope: "global_catalog",
          model: "mock/strong",
          items: [
            {
              kind: "benchmark",
              subject: "mock/strong",
              key: "swe_bench",
              value: 0.72,
              unit: "ratio",
              valid_from: null,
              observed_at: "2026-12-20",
              quality: 0.85,
              provenance: {
                source_url: "https://example.test/bench",
                confidence: "medium",
              },
            },
          ],
          total: 1,
          limit: 25,
          offset: 0,
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/benchmarks");
    expect(await screen.findByText("Data Hub provenance & freshness")).toBeInTheDocument();
    expect(await screen.findByText("2 stale Data Hub items")).toBeInTheDocument();
    expect(await screen.findByText("benchmark · swe_bench")).toBeInTheDocument();
    expect(screen.getByText("https://example.test/bench")).toBeInTheDocument();
    expect(screen.getByText("imported · global catalog")).toBeInTheDocument();
    expect(await screen.findByText("bench")).toBeInTheDocument();
  });
});

describe("Research Data Hub sources panel", () => {
  it("shows configured sources, trust levels, and stale warnings", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const base = baseFetch(url);
      if (base) return base;
      if (url.includes("/v1/ops/hub/sources")) {
        return jsonResponse({
          scope: "global_catalog",
          items: [
            {
              source_id: "opencode-public",
              source_type: "catalog",
              title: "OpenCode Public Catalog",
              url: "https://example.test/catalog",
              license: "MIT",
              fetched_at: new Date().toISOString(),
              verified_on: "2026-12-20",
              confidence: "high",
              trust_level: "official_docs",
              notes: null,
            },
          ],
          total: 1,
          limit: 25,
          offset: 0,
        });
      }
      if (url.includes("/v1/ops/hub/stale")) {
        return jsonResponse({
          scope: "global_catalog",
          as_of: "2026-12-22",
          thresholds: { price: 7 },
          items: [],
          total: 1,
          limit: 10,
          offset: 0,
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });

    renderRoute("/research");
    expect(await screen.findByText("Configured Data Hub sources")).toBeInTheDocument();
    expect(await screen.findByText("OpenCode Public Catalog")).toBeInTheDocument();
    expect(screen.getByText("official_docs")).toBeInTheDocument();
    expect(screen.getByText("high confidence")).toBeInTheDocument();
    expect(await screen.findByText("1 stale Data Hub item")).toBeInTheDocument();
  });
});
