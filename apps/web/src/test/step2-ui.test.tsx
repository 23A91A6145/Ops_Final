import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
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

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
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

describe("Step 2 first-run welcome", () => {
  it("shows the welcome panel, gateway status, and no navigation rail without an account", async () => {
    const calls: Array<{ url: string; method: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const body =
          typeof init.body === "string" && init.body ? JSON.parse(init.body) : undefined;
        calls.push({ url, method, body });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: false, signed_in: false, user: null });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: null,
            csrf: null,
            expires_at: null,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.endsWith("/v1/ops/status")) {
          return jsonResponse({ status: "ok" });
        }
        if (url.endsWith("/v1/ops/demo/run") && method === "POST") {
          return jsonResponse({
            session_id: "demo-1",
            state: "DONE",
            mode: "build",
            events: [],
            demo: {
              task: "demo",
              provider_a_failures: 1,
              provider_a_calls: 1,
              provider_b_calls: 1,
              model_switches: ["demo-a/strong -> demo-b/strong"],
              explanation: "Provider A hit a rate limit. Ops switched and continued.",
              tests_passed: true,
            },
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderAt("/");

    expect(await screen.findByRole("heading", { name: "Welcome to Ops" })).toBeInTheDocument();
    expect(await screen.findByText("Gateway online")).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Sidebar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Primary" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Sign in" })).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Never stall at a free limit. Ops finishes your task by your deadline, inside your limits — local-first, with no account required.",
      ),
    ).toBeInTheDocument();

    expect(screen.getByRole("button", { name: "Start 60-second demo" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Connect my agent" })).toHaveAttribute(
      "href",
      "/extensions",
    );
    expect(screen.getByRole("link", { name: "Add providers" })).toHaveAttribute(
      "href",
      "/providers",
    );

    await userEvent.click(screen.getByRole("button", { name: "Start 60-second demo" }));
    expect(await screen.findByText("60-second demo complete")).toBeInTheDocument();
    expect(screen.getByText("demo-a/strong -> demo-b/strong")).toBeInTheDocument();
    const demoCall = calls.find((call) => call.url.endsWith("/v1/ops/demo/run"));
    expect(demoCall?.method).toBe("POST");
    expect(demoCall?.body).toEqual({ project_root: "." });
  });

  it("keeps signed-out users with accounts redirected to onboarding", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: false, user: null });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });
    renderAt("/tasks");
    expect(await screen.findByRole("heading", { name: "Onboarding" })).toBeInTheDocument();
  });
});

describe("Step 2 Plan/Build mode", () => {
  it("sends the selected plan mode with the run request", async () => {
    const calls: Array<{ url: string; method: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const parsed =
          typeof init.body === "string" && init.body ? JSON.parse(init.body) : undefined;
        calls.push({ url, method, body: parsed });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-plan",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.endsWith("/v1/ops/agents/run") && method === "POST") {
          return jsonResponse({
            session_id: "sess-plan",
            state: "DONE",
            mode: (parsed as { mode?: string }).mode,
            summary: "planned only",
            events: [],
          });
        }
        if (url.includes("/v1/ops/approvals")) {
          return jsonResponse({ approvals: [] });
        }
        if (url.includes("/v1/ops/tasks")) {
          return jsonResponse({ tasks: [] });
        }
        if (url.includes("/v1/ops/workspace/changes")) {
          return jsonResponse({ changes: [] });
        }
        if (url.includes("/v1/ops/checkpoints/")) {
          return jsonResponse({ session_id: "sess-plan", checkpoints: [] });
        }
        if (url.includes("/v1/ops/agents/sess-plan/events")) {
          return jsonResponse({ session_id: "sess-plan", events: [] });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderAt("/tasks");
    const taskInput = await screen.findByLabelText("Task");
    await waitFor(() => expect(taskInput).toBeEnabled());
    const planButton = screen.getByRole("button", { name: "Plan" });
    expect(planButton).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(planButton);
    expect(planButton).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.getByText("Plan is read-only: files and shell commands are blocked."),
    ).toBeInTheDocument();
    await userEvent.type(taskInput, "Outline the fix");
    await userEvent.click(screen.getByRole("button", { name: "Run mission" }));

    await waitFor(() => {
      const runCall = calls.find((call) => call.url.endsWith("/v1/ops/agents/run"));
      expect(runCall?.method).toBe("POST");
      expect(runCall?.body).toEqual({
        task: "Outline the fix",
        project_root: ".",
        verify: true,
        mode: "plan",
      });
    });
  });
});
