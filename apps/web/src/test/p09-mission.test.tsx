import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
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

const PENDING_APPROVAL = {
  id: "appr-1234",
  approval_id: "appr-1234",
  session_id: "sess-approval",
  run_id: "run-approval",
  step_index: 0,
  action: "edit_file src/auth.py",
  state: "pending",
  risk: "high",
  summary: "Update auth role assignment",
  diff: "--- a/src/auth.py\n+++ b/src/auth.py\n-role = 'viewer'\n+role = 'admin'",
  diff_sha256: "c".repeat(64),
  files: ["src/auth.py"],
  requested_at: new Date().toISOString(),
};

const AWAITING_RUN = {
  session_id: "sess-approval",
  run_id: "run-approval",
  task_id: "task-1",
  state: "AWAITING_APPROVAL",
  task: "Fix auth",
  project_root: ".",
  summary: "awaiting approval appr-1234",
  pending_approval: "appr-1234",
  approvals: ["appr-1234"],
  elapsed_ms: 1200,
  tokens_used: 12,
  plan: {
    source: "heuristic",
    steps: [
      {
        id: "step-1",
        title: "Edit auth module",
        type: "edit",
        risk: "high",
        estimated_tokens: 400,
        estimated_seconds: 30,
      },
    ],
  },
  steps: [
    {
      index: 0,
      id: "step-1",
      title: "Edit auth module",
      type: "edit",
      risk: "high",
      success: true,
      summary: "staged edit awaiting approval",
      files_touched: ["src/auth.py"],
      diff: PENDING_APPROVAL.diff,
      approval_id: null,
      router: {},
      verification: {},
    },
  ],
  verification: { passed: true, summary: "verification passed" },
  events: [
    {
      kind: "approval_requested",
      agent: "orchestrator",
      session_id: "sess-approval",
      step_index: 0,
      message: "awaiting approval appr-1234",
      data: { approval_id: "appr-1234" },
    },
  ],
};

function doneRun() {
  return {
    ...AWAITING_RUN,
    state: "DONE",
    summary: "completed",
    pending_approval: null,
    approvals: ["appr-1234"],
    steps: [
      {
        ...AWAITING_RUN.steps[0],
        approval_id: "appr-1234",
        summary: "applied approved edit",
      },
    ],
    events: [
      ...AWAITING_RUN.events,
      {
        kind: "approval_applied",
        agent: "orchestrator",
        session_id: "sess-approval",
        step_index: 0,
        message: "applied approved edit",
        data: { approval_id: "appr-1234" },
      },
    ],
  };
}

function renderMission() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/mission"]}>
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
});

describe("Mission Control page", () => {
  it("redirects signed-out users to onboarding before running a mission", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/v1/ops/auth/status")) {
        return jsonResponse({ enabled: true, has_users: true, signed_in: false, user: null });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    });
    renderMission();
    expect(await screen.findByRole("heading", { name: "Onboarding" })).toBeInTheDocument();
  });

  it("runs a mission, pauses at approval, and approves with resume", async () => {
    let decided: "approve" | "reject" | null = null;
    const calls: Array<{ method: string; url: string; body: unknown; headers: Headers }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const parsed =
          typeof init.body === "string" && init.body
            ? (JSON.parse(init.body) as unknown)
            : undefined;
        calls.push({ method, url, body: parsed, headers: new Headers(init.headers) });

        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-mission",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/approvals") && method === "GET") {
          const approval =
            decided === "approve"
              ? {
                  ...PENDING_APPROVAL,
                  state: "approved",
                  decided_by: "dev@example.com",
                  decided_at: new Date().toISOString(),
                  note: "looks safe",
                }
              : decided === "reject"
                ? {
                    ...PENDING_APPROVAL,
                    state: "rejected",
                    decided_by: "dev@example.com",
                    decided_at: new Date().toISOString(),
                    note: "too risky",
                  }
                : PENDING_APPROVAL;
          return jsonResponse({ approvals: [approval] });
        }
        if (url.endsWith("/v1/ops/agents/run") && method === "POST") {
          return jsonResponse(AWAITING_RUN);
        }
        if (url.includes("/v1/ops/approvals/appr-1234/decision") && method === "POST") {
          const body = parsed as { decision: "approve" | "reject" };
          decided = body.decision;
          return jsonResponse({
            ...PENDING_APPROVAL,
            state: decided === "approve" ? "approved" : "rejected",
            decided_by: "dev@example.com",
            note: (parsed as { note?: string }).note ?? null,
            resume_required: true,
          });
        }
        if (url.endsWith("/v1/ops/agents/sess-approval/resume") && method === "POST") {
          if (decided === "reject") {
            return jsonResponse({
              ...AWAITING_RUN,
              state: "BLOCKED",
              blocked: true,
              summary: "approval rejected: too risky",
            });
          }
          return jsonResponse(doneRun());
        }
        if (url.includes("/v1/ops/checkpoints/sess-approval")) {
          return jsonResponse({
            session_id: "sess-approval",
            checkpoints: [
              {
                checkpoint_id: "ckpt-1",
                session_id: "sess-approval",
                run_id: "run-approval",
                step_index: 0,
                state: "AWAITING_APPROVAL",
                summary: "awaiting approval appr-1234",
                created_at: new Date().toISOString(),
              },
            ],
          });
        }
        if (url.includes("/v1/ops/agents/sess-approval/events")) {
          return jsonResponse({
            session_id: "sess-approval",
            events: decided ? doneRun().events : AWAITING_RUN.events,
          });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderMission();
    const taskInput = await screen.findByLabelText("Task");
    await waitFor(() => expect(taskInput).toBeEnabled());
    await userEvent.type(taskInput, "Fix auth");
    await userEvent.click(screen.getByRole("button", { name: "Run mission" }));

    expect(await screen.findByText("Waiting for review")).toBeInTheDocument();
    expect(screen.getAllByText("AWAITING_APPROVAL").length).toBeGreaterThan(0);
    expect(screen.getByText("edit_file src/auth.py")).toBeInTheDocument();
    expect(screen.getAllByText("src/auth.py").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Edit auth module/).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "View live stream" })).toHaveAttribute(
      "href",
      "/sessions?session_id=sess-approval&tab=stream",
    );
    expect(screen.getByRole("link", { name: "View checkpoints" })).toHaveAttribute(
      "href",
      "/sessions?session_id=sess-approval&tab=checkpoints",
    );

    const runCall = calls.find((call) => call.url.endsWith("/v1/ops/agents/run"));
    expect(runCall?.method).toBe("POST");
    expect(runCall?.body).toEqual({
      task: "Fix auth",
      project_root: ".",
      verify: true,
      mode: "build",
    });
    expect(runCall?.headers.get("x-ops-csrf")).toBe("csrf-mission");

    await userEvent.type(screen.getByLabelText("Decision note for appr-1234"), "looks safe");
    await userEvent.click(screen.getByRole("button", { name: "Approve & resume" }));

    expect((await screen.findAllByText("completed")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("DONE").length).toBeGreaterThan(0);
    expect(await screen.findByText("No pending approvals")).toBeInTheDocument();
    expect(screen.getAllByText("applied approved edit").length).toBeGreaterThan(0);

    const decisionIndex = calls.findIndex((call) =>
      call.url.includes("/v1/ops/approvals/appr-1234/decision"),
    );
    const resumeIndex = calls.findIndex((call) =>
      call.url.endsWith("/v1/ops/agents/sess-approval/resume"),
    );
    expect(decisionIndex).toBeGreaterThan(-1);
    expect(resumeIndex).toBeGreaterThan(decisionIndex);
    expect(calls[decisionIndex]?.method).toBe("POST");
    expect(calls[decisionIndex]?.body).toEqual({ decision: "approve", note: "looks safe" });
    expect(calls[decisionIndex]?.headers.get("x-ops-csrf")).toBe("csrf-mission");
    expect(calls[resumeIndex]?.method).toBe("POST");
  });

  it("rejects a pending approval and resumes into a blocked run without applying", async () => {
    const calls: Array<{ method: string; url: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const parsed =
          typeof init.body === "string" && init.body
            ? (JSON.parse(init.body) as unknown)
            : undefined;
        calls.push({ method, url, body: parsed });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-mission",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/approvals") && method === "GET") {
          return jsonResponse({ approvals: [PENDING_APPROVAL] });
        }
        if (url.endsWith("/v1/ops/agents/run") && method === "POST") {
          return jsonResponse(AWAITING_RUN);
        }
        if (url.includes("/v1/ops/approvals/appr-1234/decision") && method === "POST") {
          return jsonResponse({
            ...PENDING_APPROVAL,
            state: "rejected",
            decided_by: "dev@example.com",
            note: "too risky",
            resume_required: true,
          });
        }
        if (url.endsWith("/v1/ops/agents/sess-approval/resume") && method === "POST") {
          return jsonResponse({
            ...AWAITING_RUN,
            state: "BLOCKED",
            blocked: true,
            summary: "approval rejected: too risky",
          });
        }
        if (url.includes("/v1/ops/checkpoints/sess-approval")) {
          return jsonResponse({ session_id: "sess-approval", checkpoints: [] });
        }
        if (url.includes("/v1/ops/agents/sess-approval/events")) {
          return jsonResponse({ session_id: "sess-approval", events: AWAITING_RUN.events });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderMission();
    const taskInput = await screen.findByLabelText("Task");
    await waitFor(() => expect(taskInput).toBeEnabled());
    await userEvent.type(taskInput, "Fix auth");
    await userEvent.click(screen.getByRole("button", { name: "Run mission" }));
    await screen.findByText("Waiting for review");

    await userEvent.type(screen.getByLabelText("Decision note for appr-1234"), "too risky");
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));

    expect((await screen.findAllByText("approval rejected: too risky")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("BLOCKED").length).toBeGreaterThan(0);

    const decisionCall = calls.find((call) =>
      call.url.includes("/v1/ops/approvals/appr-1234/decision"),
    );
    expect(decisionCall?.body).toEqual({ decision: "reject", note: "too risky" });
    expect(
      calls.some(
        (call) =>
          call.url.endsWith("/v1/ops/agents/sess-approval/resume") && call.method === "POST",
      ),
    ).toBe(true);
    await waitFor(() => {
      expect(calls.some((call) => call.url.includes("/v1/ops/approvals"))).toBe(true);
    });
  });
});

describe("Mission errors", () => {
  it("surfaces the exact API error in the mission form", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-error",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.includes("/v1/ops/approvals") && method === "GET") {
          return jsonResponse({ approvals: [] });
        }
        if (url.includes("/v1/ops/checkpoints/")) {
          return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
        }
        if (url.endsWith("/v1/ops/agents/run") && method === "POST") {
          return jsonResponse(
            { error: { message: "daily paid cap reached: $0.00 remains", code: "cap_exceeded" } },
            429,
          );
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderMission();
    const taskInput = await screen.findByLabelText("Task");
    await waitFor(() => expect(taskInput).toBeEnabled());
    await userEvent.type(taskInput, "Fix auth");
    await userEvent.click(screen.getByRole("button", { name: "Run mission" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "daily paid cap reached: $0.00 remains",
    );
  });
});

describe("Mission task board", () => {
  it("lists persisted tasks and loads one into the mission form", async () => {
    const calls: Array<{ method: string; url: string; body: unknown; headers: Headers }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const parsed =
          typeof init.body === "string" && init.body
            ? (JSON.parse(init.body) as unknown)
            : undefined;
        calls.push({ method, url, body: parsed, headers: new Headers(init.headers) });
        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-board",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.endsWith("/v1/ops/tasks") && method === "GET") {
          return jsonResponse({
            tasks: [
              {
                task_id: "task-42",
                text: "Stored board task",
                project_root: "stored-root",
                status: "ready",
                created_at: new Date().toISOString(),
                deadline: null,
                mode: null,
                privacy: null,
                plan: [],
                steps: [],
              },
            ],
          });
        }
        if (url.includes("/v1/ops/approvals") && method === "GET") {
          return jsonResponse({ approvals: [] });
        }
        if (url.endsWith("/v1/ops/agents/run") && method === "POST") {
          return jsonResponse(AWAITING_RUN);
        }
        if (url.includes("/v1/ops/checkpoints/sess-approval")) {
          return jsonResponse({ session_id: "sess-approval", checkpoints: [] });
        }
        if (url.includes("/v1/ops/agents/sess-approval/events")) {
          return jsonResponse({ session_id: "sess-approval", events: [] });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderMission();

    expect(await screen.findByRole("heading", { name: "Task board" })).toBeInTheDocument();
    expect(await screen.findByText("Stored board task")).toBeInTheDocument();
    expect(screen.getByText("task-42")).toBeInTheDocument();
    expect(screen.getByText("ready")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Load task" }));

    expect((screen.getByLabelText("Task") as HTMLTextAreaElement).value).toBe(
      "Stored board task",
    );
    expect((screen.getByLabelText("Project root") as HTMLInputElement).value).toBe(
      "stored-root",
    );

    await userEvent.click(screen.getByRole("button", { name: "Run mission" }));

    await waitFor(() => {
      const runCall = calls.find((call) => call.url.endsWith("/v1/ops/agents/run"));
      expect(runCall?.method).toBe("POST");
      expect(runCall?.body).toEqual({
        task: "Stored board task",
        project_root: "stored-root",
        verify: true,
        mode: "build",
      });
      expect(runCall?.headers.get("x-ops-csrf")).toBe("csrf-board");
    });
  });
});
